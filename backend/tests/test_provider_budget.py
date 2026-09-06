"""Counting what we spend, and refusing to spend past a cap.

Risk C1 happened because nobody was counting: the cost of a delivery was spread
across a Twilio bill, a Google bill and an assumption, and the assumption was
wrong by six times.

The cap that counting makes possible has one rule that matters more than the
rest, and it is the test at the bottom of this file: **the cap degrades comms
policy, it never strands a package**. A recipient waiting for a parcel, holding
a tracking link and a handover PIN, did not choose their courier's billing plan.
Cutting their text to save two-tenths of a pesewa would be the wrong trade in
every direction.
"""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
from app.modules.enums import UsageKind
from app.modules.metering.models import UsageEvent
from app.modules.metering.service import MeteringService
from app.modules.metering.sms import MeteredSmsSender
from app.modules.tenants.models import Tenant


class RecordingSender:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str, bool]] = []

    async def send(self, phone: str, message: str, *, essential: bool = True) -> None:
        self.sent.append((phone, message, essential))


async def _set_budget(
    sessionmaker: async_sessionmaker[AsyncSession], minor: int | None
) -> None:
    async with sessionmaker() as session:
        tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
        tenant.monthly_provider_budget_minor = minor
        await session.commit()


# -- metering ---------------------------------------------------------------


async def test_a_send_is_recorded_with_what_it_cost(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    inner = RecordingSender()
    async with sessionmaker() as session:
        sender = MeteredSmsSender(
            inner, MeteringService(session), cost_minor=3, provider="arkesel"
        )
        await sender.send("+233209876543", "Your parcel is on the way.")
        await session.commit()

    async with sessionmaker() as session:
        rows = (await session.execute(select(UsageEvent))).scalars().all()
    assert len(inner.sent) == 1
    assert len(rows) == 1
    assert rows[0].kind is UsageKind.SMS
    assert rows[0].provider_cost_minor == 3
    assert rows[0].provider == "arkesel"


async def test_the_same_send_twice_is_billed_once(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Everything upstream retries — a redelivered task, a replayed webhook —
    and "at least once" is the only guarantee any of it offers. Billing a fleet
    twice for one text is not an acceptable rounding error."""
    inner = RecordingSender()
    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=3)
        await sender.send("+233209876543", "Your parcel is on the way.")
        await sender.send("+233209876543", "Your parcel is on the way.")
        await session.commit()

    async with sessionmaker() as session:
        rows = (await session.execute(select(UsageEvent))).scalars().all()
    assert len(rows) == 1, "the retry was billed"


async def test_a_different_message_to_one_recipient_is_billed_separately(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A tracking link and a later delay notice are two texts and two costs."""
    inner = RecordingSender()
    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=3)
        await sender.send("+233209876543", "On the way.")
        await sender.send("+233209876543", "Running late.")
        await session.commit()

    async with sessionmaker() as session:
        rows = (await session.execute(select(UsageEvent))).scalars().all()
    assert len(rows) == 2


async def test_a_duplicate_meter_does_not_undo_the_work_it_was_measuring(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The savepoint. A plain rollback on the duplicate would take the
    surrounding transaction with it — failing a real delivery because we tried
    to bill for it twice, which is the worst way for an accounting detail to
    behave."""
    async with sessionmaker() as session:
        metering = MeteringService(session)
        assert await metering.record(UsageKind.SMS, external_event_id="dupe") is True
        assert await metering.record(UsageKind.SMS, external_event_id="dupe") is False
        # The session is still usable, which is the whole point.
        assert await metering.record(UsageKind.SMS, external_event_id="other") is True
        await session.commit()

    async with sessionmaker() as session:
        rows = (await session.execute(select(UsageEvent))).scalars().all()
    assert {r.external_event_id for r in rows} == {"dupe", "other"}


async def test_a_fleet_on_its_own_account_costs_us_nothing(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Metered, because a fleet wants to see its own volume — but at zero cost,
    because billing back a charge we never paid would be inventing one."""
    inner = RecordingSender()
    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=0)
        await sender.send("+233209876543", "hello")
        await session.commit()

    async with sessionmaker() as session:
        row = (await session.execute(select(UsageEvent))).scalar_one()
    assert row.provider_cost_minor == 0


async def test_spend_is_summed_per_fleet(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    async def spend_for(tenant_id: uuid.UUID, texts: int) -> None:
        token = current_tenant_id.set(tenant_id)
        try:
            async with sessionmaker() as session:
                sender = MeteredSmsSender(
                    RecordingSender(), MeteringService(session), cost_minor=3
                )
                for i in range(texts):
                    await sender.send(f"+2332000000{i}", f"msg {i}")
                await session.commit()
        finally:
            current_tenant_id.reset(token)

    await spend_for(DEFAULT_TENANT_ID, 4)
    await spend_for(rival_tenant, 1)

    for tenant_id, expected in ((DEFAULT_TENANT_ID, 12), (rival_tenant, 3)):
        token = current_tenant_id.set(tenant_id)
        try:
            async with sessionmaker() as session:
                spend = await MeteringService(session).spend_this_month()
        finally:
            current_tenant_id.reset(token)
        assert spend.spent_minor == expected


# -- the cap ----------------------------------------------------------------


async def test_no_budget_means_no_cap(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        assert await MeteringService(session).may_send(essential=False) is True


async def test_a_bulk_send_stops_at_the_budget(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """One fleet importing five thousand jobs must not spend four figures of our
    money overnight."""
    await _set_budget(sessionmaker, 6)
    inner = RecordingSender()

    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=3)
        for i in range(4):
            await sender.send(f"+23320000000{i}", f"promo {i}", essential=False)
        await session.commit()

    # Two sends fill the budget; the rest are suppressed.
    assert len(inner.sent) == 2


async def test_the_cap_never_strands_a_package(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The rule that matters.

    With the budget fully spent, a bulk message is suppressed and the
    recipient's handover code still goes out. The person waiting for the parcel
    did not choose their courier's billing plan.
    """
    await _set_budget(sessionmaker, 3)
    inner = RecordingSender()

    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=3)
        await sender.send("+233200000001", "fills the budget", essential=False)
        await session.commit()

    async with sessionmaker() as session:
        spend = await MeteringService(session).spend_this_month()
        assert spend.exhausted is True

        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=3)
        await sender.send("+233200000002", "a promo", essential=False)
        await sender.send(
            "+233200000003", "Your handover PIN is 4821.", essential=True
        )
        await session.commit()

    delivered = [m for _, m, _ in inner.sent]
    assert "a promo" not in delivered, "a bulk send survived an exhausted budget"
    assert "Your handover PIN is 4821." in delivered, (
        "a recipient's handover code was cut by a billing cap — the cap is "
        "meant to degrade comms policy, never to strand a package"
    )


async def test_essential_is_the_default(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """So a send path added later is never quietly dropped by a cap nobody
    remembered to think about. The failure mode of this default is a bill, which
    gets noticed; the other way round is a missing text, which does not."""
    await _set_budget(sessionmaker, 1)
    inner = RecordingSender()

    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=5)
        await sender.send("+233200000001", "fills it")
        await session.commit()
    async with sessionmaker() as session:
        sender = MeteredSmsSender(inner, MeteringService(session), cost_minor=5)
        await sender.send("+233200000002", "still goes")
        await session.commit()

    assert len(inner.sent) == 2


async def test_the_warning_threshold_fires_before_the_stop(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """So a fleet hears about it before its texts stop, not after."""
    await _set_budget(sessionmaker, 10)
    async with sessionmaker() as session:
        sender = MeteredSmsSender(
            RecordingSender(), MeteringService(session), cost_minor=8
        )
        await sender.send("+233200000001", "one")
        await session.commit()

    async with sessionmaker() as session:
        spend = await MeteringService(session).spend_this_month()
    assert spend.warning is True
    assert spend.exhausted is False
