"""The dormant-rider sweep — kick out riders who stopped coming online.

Riders who haven't come online for a long time are deactivated by a nightly job
so the dispatchable pool and admin roster don't fill with accounts that have gone
quiet. Deactivation reuses the moderation ban gate (a banned rider can't go
online, accept offers, or be dispatched), logged with its own ``deactivate``
action so it's distinct from a misconduct ban.

These drive :class:`InactiveRiderService` directly against a fake DB (like the
presence-reaper tests), plus a couple of checks that the "last seen online" clock
the sweep reads is stamped where it should be.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.enums import UserRole
from app.modules.riders.lifecycle import InactiveRiderService
from app.modules.riders.models import Rider, RiderModerationEvent
from app.modules.riders.repository import RiderRepository
from app.modules.riders.schemas import RiderOnlineUpdate
from app.modules.riders.service import RiderService
from app.modules.users.models import User


async def _seed_rider(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    last_online_days_ago: int | None,
    joined_days_ago: int = 1,
    is_online: bool = False,
    is_banned: bool = False,
    role: UserRole = UserRole.RIDER,
) -> uuid.UUID:
    """A rider user + rider row with a chosen last-online / sign-up age."""
    user_id = uuid.uuid4()
    now = datetime.now(UTC)
    last_online = (
        None if last_online_days_ago is None
        else now - timedelta(days=last_online_days_ago)
    )
    async with sessionmaker() as session:
        session.add(
            User(
                id=user_id,
                phone=f"+23320{uuid.uuid4().int % 10_000_000:07d}",
                role=role,
                is_banned=is_banned,
                created_at=now - timedelta(days=joined_days_ago),
            )
        )
        session.add(
            Rider(
                user_id=user_id,
                is_online=is_online,
                last_online_at=last_online,
                created_at=now - timedelta(days=joined_days_ago),
            )
        )
        await session.commit()
    return user_id


def _service(session: AsyncSession, settings) -> InactiveRiderService:
    return InactiveRiderService(RiderRepository(session), settings)


async def _run_sweep(
    sessionmaker: async_sessionmaker[AsyncSession], settings
) -> int:
    async with sessionmaker() as session:
        count = await _service(session, settings).deactivate_inactive()
        await session.commit()
        return count


async def _reload(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> tuple[User, Rider]:
    async with sessionmaker() as session:
        user = await session.get(User, user_id)
        rider = await RiderRepository(session).get_by_user(user_id)
        assert user is not None and rider is not None
        return user, rider


async def _moderation_events(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> list[RiderModerationEvent]:
    async with sessionmaker() as session:
        result = await session.execute(
            select(RiderModerationEvent).where(
                RiderModerationEvent.user_id == user_id
            )
        )
        return list(result.scalars().all())


async def test_dormant_rider_is_deactivated(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who last came online long ago is banned and knocked offline, with a
    ``deactivate`` moderation entry recording why."""
    settings = get_settings()  # inactive_rider_max_days = 30
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=40)

    assert await _run_sweep(sessionmaker, settings) == 1

    user, rider = await _reload(sessionmaker, user_id)
    assert user.is_banned is True
    assert user.banned_at is not None
    assert user.ban_reason and "30 days" in user.ban_reason
    assert rider.is_online is False

    events = await _moderation_events(sessionmaker, user_id)
    assert len(events) == 1
    assert events[0].action == "deactivate"
    assert events[0].actor == "system"


async def test_recently_online_rider_is_spared(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=5)

    assert await _run_sweep(sessionmaker, settings) == 0

    user, _rider = await _reload(sessionmaker, user_id)
    assert user.is_banned is False
    assert await _moderation_events(sessionmaker, user_id) == []


async def test_currently_online_rider_is_never_dormant(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider on a long unbroken online stretch has a stale ``last_online_at`` but
    is still online — the sweep must not mistake them for dormant."""
    settings = get_settings()
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=90, is_online=True
    )

    assert await _run_sweep(sessionmaker, settings) == 0
    user, _rider = await _reload(sessionmaker, user_id)
    assert user.is_banned is False


async def test_already_banned_rider_is_left_alone(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """An already-banned dormant rider isn't re-banned — no duplicate log entry."""
    settings = get_settings()
    user_id = await _seed_rider(
        sessionmaker, last_online_days_ago=99, is_banned=True
    )

    assert await _run_sweep(sessionmaker, settings) == 0
    assert await _moderation_events(sessionmaker, user_id) == []


async def test_never_online_rider_counts_from_signup(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who never came online is measured from sign-up: an old account goes,
    a freshly-signed-up one stays."""
    settings = get_settings()
    old = await _seed_rider(
        sessionmaker, last_online_days_ago=None, joined_days_ago=45
    )
    fresh = await _seed_rider(
        sessionmaker, last_online_days_ago=None, joined_days_ago=2
    )

    assert await _run_sweep(sessionmaker, settings) == 1

    assert (await _reload(sessionmaker, old))[0].is_banned is True
    assert (await _reload(sessionmaker, fresh))[0].is_banned is False


async def test_zero_window_disables_the_sweep(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings().model_copy(update={"inactive_rider_max_days": 0})
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=365)

    assert await _run_sweep(sessionmaker, settings) == 0
    assert (await _reload(sessionmaker, user_id))[0].is_banned is False


async def test_sweep_is_idempotent(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    await _seed_rider(sessionmaker, last_online_days_ago=60)

    assert await _run_sweep(sessionmaker, settings) == 1
    # Second pass finds the (now banned) rider already handled.
    assert await _run_sweep(sessionmaker, settings) == 0


async def test_notifies_deactivated_rider(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The sweep sends the rider a heads-up so a returning rider knows why they're
    locked out — best-effort, after the deactivation is flushed."""
    settings = get_settings()
    user_id = await _seed_rider(sessionmaker, last_online_days_ago=40)

    sent: list[tuple[uuid.UUID, str]] = []

    class RecordingNotifier:
        async def notify_offer(self, *a, **k):  # pragma: no cover - unused
            return None

        async def notify_status(self, *a, **k):  # pragma: no cover - unused
            return None

        async def notify_milestone(self, uid, *, title, body):
            sent.append((uid, title))

        async def notify_document_expiring(self, *a, **k):  # pragma: no cover
            return None

    async with sessionmaker() as session:
        service = InactiveRiderService(
            RiderRepository(session), settings, RecordingNotifier()
        )
        await service.deactivate_inactive()
        await session.commit()

    assert sent == [(user_id, "Your rider account was deactivated")]


# ----- the "last seen online" clock the sweep reads -------------------------


async def test_going_online_then_offline_stamps_last_online(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """set_online refreshes ``last_online_at`` when a rider comes online and when
    an online session ends — the two moments the dormancy clock resets."""
    user_id = uuid.uuid4()
    async with sessionmaker() as session:
        session.add(User(id=user_id, phone="+233241111111", role=UserRole.RIDER))
        await session.commit()

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(
            user_id, RiderOnlineUpdate(is_online=True, current_lat=5.5, current_lng=-0.2)
        )
        await session.commit()
        online_at = rider.last_online_at
    assert online_at is not None

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(user_id, RiderOnlineUpdate(is_online=False))
        await session.commit()
        offline_at = rider.last_online_at
    assert offline_at is not None and offline_at >= online_at


async def test_redundant_offline_ping_does_not_refresh_clock(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider who is already offline pinging offline again mustn't look active —
    the dormancy clock stays put."""
    user_id = uuid.uuid4()
    stale = datetime.now(UTC) - timedelta(days=50)
    async with sessionmaker() as session:
        session.add(User(id=user_id, phone="+233242222222", role=UserRole.RIDER))
        session.add(Rider(user_id=user_id, is_online=False, last_online_at=stale))
        await session.commit()

    async with sessionmaker() as session:
        service = RiderService(RiderRepository(session))
        rider = await service.set_online(user_id, RiderOnlineUpdate(is_online=False))
        await session.commit()
        # SQLite round-trips a naive datetime; the instant is what matters.
        assert rider.last_online_at.replace(tzinfo=UTC) == stale
