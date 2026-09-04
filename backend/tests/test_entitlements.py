"""What a plan lets a fleet do, and what happens at the edge of it.

Two guards, and they fail in opposite directions on purpose.

``require_feature`` fails **closed**: a fleet with no plan, or the wrong one,
does not get the feature. The clearest case is masked calling, where Twilio
bills us per minute — a gate that failed open would let anyone on the cheapest
tier spend our voice minutes (risk C2).

``require_capacity`` is checked only where a rider **joins**, never while one
works. A capacity limit that could strand a rider at a pickup would be a worse
product than no limit at all.
"""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.tenancy import DEFAULT_TENANT_ID
from app.modules.enums import UserRole
from app.modules.tenants.models import Tenant
from app.modules.tenants.seed import PLAN_IDS
from app.modules.users.models import User


async def _on_plan(
    sessionmaker: async_sessionmaker[AsyncSession], tier: str | None
) -> None:
    async with sessionmaker() as session:
        tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
        tenant.plan_id = PLAN_IDS[tier] if tier else None
        await session.commit()


async def _riders(
    sessionmaker: async_sessionmaker[AsyncSession], count: int
) -> None:
    async with sessionmaker() as session:
        for i in range(count):
            session.add(
                User(phone=f"+2332012000{i:02d}", name=f"Rider {i}", role=UserRole.RIDER)
            )
        await session.commit()


# -- features ---------------------------------------------------------------


async def test_a_starter_fleet_cannot_spend_our_voice_minutes(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The gate that matters: a 402, not a Twilio charge."""
    await _on_plan(sessionmaker, "starter")

    response = await client.get(
        f"/api/v1/deliveries/{uuid.uuid4()}/calls", headers=auth_headers
    )
    assert response.status_code == 402, response.text
    body = response.json()["error"]
    assert body["code"] == "plan_limit"
    # The message names the remedy. "Not available on your plan" without saying
    # which plan fixes it is an unanswerable thing to read.
    assert "pro" in body["message"].lower()
    assert body["details"]["required_tier"] == "pro"


async def test_a_pro_fleet_may_use_masked_calling(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _on_plan(sessionmaker, "pro")
    response = await client.get(
        f"/api/v1/deliveries/{uuid.uuid4()}/calls", headers=auth_headers
    )
    assert response.status_code != 402, response.text


async def test_a_fleet_with_no_plan_gets_no_paid_feature(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Entitlements fail closed. A missing plan meaning "everything" is how a
    misconfiguration turns into a provider bill."""
    await _on_plan(sessionmaker, None)
    response = await client.get(
        f"/api/v1/deliveries/{uuid.uuid4()}/calls", headers=auth_headers
    )
    assert response.status_code == 402, response.text


# -- capacity ---------------------------------------------------------------


async def test_a_fleet_at_its_rider_cap_cannot_onboard_another(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Starter covers ten riders. The eleventh is refused with a 402 naming the
    limit — and the refusal reaches somebody doing admin, not a rider at a
    pickup."""
    await _on_plan(sessionmaker, "starter")
    await _riders(sessionmaker, 10)

    response = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert response.status_code == 402, response.text
    details = response.json()["error"]["details"]
    assert details["limit"] == 10
    assert details["current"] >= 10


async def test_riders_already_on_the_roster_keep_working_at_the_cap(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The property that makes a capacity limit safe to enforce at all.

    The cap is checked where a rider is *created*. An existing rider's profile
    read takes the other branch entirely, so no billing state can put somebody
    mid-shift out of a job.
    """
    from app.modules.riders.models import Rider
    from tests.conftest import TEST_PHONE

    # This caller is already a rider, then the fleet fills up around them.
    await _on_plan(sessionmaker, "pro")
    first = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert first.status_code == 200, first.text

    await _on_plan(sessionmaker, "starter")
    await _riders(sessionmaker, 12)

    async with sessionmaker() as session:
        from sqlalchemy import select

        existing = (
            await session.execute(select(User).where(User.phone == TEST_PHONE))
        ).scalar_one()
        rider = (
            await session.execute(select(Rider).where(Rider.user_id == existing.id))
        ).scalar_one_or_none()
    assert rider is not None, "the caller really is on the roster"

    again = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert again.status_code == 200, (
        "a rider already on the roster was locked out by a billing limit"
    )


async def test_an_unlimited_plan_has_no_cap(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _on_plan(sessionmaker, "pro_max")
    await _riders(sessionmaker, 30)
    response = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert response.status_code == 200, response.text


async def test_the_cap_counts_only_this_fleets_riders(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> None:
    """A rival's roster must not fill up our plan."""
    from app.core.tenancy import current_tenant_id

    await _on_plan(sessionmaker, "starter")
    token = current_tenant_id.set(rival_tenant)
    try:
        await _riders(sessionmaker, 20)
    finally:
        current_tenant_id.reset(token)

    response = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert response.status_code == 200, response.text
