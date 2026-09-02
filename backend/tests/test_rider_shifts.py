"""Launch hourly pay — shift clock-in/out, wages, and the global launch switch.

Whether riders are paid hourly is a platform-wide launch setting (an income
guarantee while sender demand is thin), toggled from the admin console — not a
per-rider attribute. While it's on, riders clock shifts and the wages fold into
their withdrawable balance; turning it off platform-wide stops shifts for
everyone.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.dispatch.offer_store import OfferStore
from app.modules.riders.location_store import RiderLocationStore
from app.modules.riders.models import RiderShift

_ADMIN = {"X-Admin-Key": "test-admin-key"}
_PICKUP = (5.5560, -0.1820)


class _NoopDispatcher:
    def enqueue_dispatch(self, *a, **k) -> None: ...
    def schedule_timeout(self, *a, **k) -> None: ...


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


@pytest.fixture
def _no_verification(monkeypatch: pytest.MonkeyPatch):
    """Treat every rider as verified so tests reach the fatigue gate directly."""
    get_settings.cache_clear()
    monkeypatch.setenv("REQUIRE_RIDER_VERIFICATION", "false")
    yield
    get_settings.cache_clear()


async def _seed_full_day_shift(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> None:
    """A completed shift covering the whole daily allowance, within the last 24h."""
    now = datetime.now(UTC)
    cap = get_settings().max_shift_hours
    async with sessionmaker() as session:
        session.add(
            RiderShift(
                user_id=user_id,
                started_at=now - timedelta(hours=cap),
                ended_at=now,
                hourly_rate=15.0,
                earnings=cap * 15.0,
            )
        )
        await session.commit()


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _user_id(client: AsyncClient, headers: dict[str, str]) -> str:
    return (await client.get("/api/v1/users/me", headers=headers)).json()["id"]


async def test_earnings_reflects_global_pay_mode(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    # Launch hourly pay is on by default → riders read as hourly.
    before = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert before.status_code == 200, before.text
    assert before.json()["pay_mode"] == "hourly"

    # Turn it off platform-wide → everyone is on per-delivery.
    await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"hourly_pay_enabled": False}
    )
    after = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert after.json()["pay_mode"] == "per_delivery"


async def test_clock_in_out_lifecycle(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await client.get("/api/v1/riders/me", headers=auth_headers)  # ensure rider row

    ci = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert ci.status_code == 201, ci.text
    assert ci.json()["ended_at"] is None

    # Already clocked in → can't start a second shift.
    dup = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert dup.status_code == 409, dup.text

    active = await client.get("/api/v1/riders/shifts/active", headers=auth_headers)
    assert active.status_code == 200, active.text

    co = await client.post("/api/v1/riders/shifts/clock-out", headers=auth_headers)
    assert co.status_code == 200, co.text
    assert co.json()["ended_at"] is not None
    assert co.json()["earnings"] >= 0

    # No open shift now.
    assert (
        await client.get("/api/v1/riders/shifts/active", headers=auth_headers)
    ).status_code == 404
    assert (
        await client.post("/api/v1/riders/shifts/clock-out", headers=auth_headers)
    ).status_code == 409


async def test_hourly_wages_count_toward_earnings(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:

    uid = uuid.UUID(await _user_id(client, auth_headers))
    started = datetime.now(UTC) - timedelta(hours=2)
    async with sessionmaker() as session:
        session.add(
            RiderShift(
                user_id=uid,
                started_at=started,
                ended_at=started + timedelta(hours=2),
                hourly_rate=15.0,
                earnings=30.0,
            )
        )
        await session.commit()

    earnings = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert earnings.status_code == 200, earnings.text
    body = earnings.json()
    assert body["hourly_earned"] == 30.0
    assert body["total_earned"] == 30.0
    # No balance any more: the fleet employs and pays the rider, so this is a
    # statement of work done, not a wallet we settle from (modules/payouts is
    # gone). See RiderEarningsRead.
    assert "available_balance" not in body


async def test_clock_in_blocked_after_daily_hour_limit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:

    await client.get("/api/v1/riders/me", headers=auth_headers)  # hourly rider row
    uid = uuid.UUID(await _user_id(client, auth_headers))
    now = datetime.now(UTC)
    cap = get_settings().max_shift_hours
    # A completed shift covering the whole daily allowance, within the last 24h.
    async with sessionmaker() as session:
        session.add(
            RiderShift(
                user_id=uid,
                started_at=now - timedelta(hours=cap),
                ended_at=now,
                hourly_rate=15.0,
                earnings=cap * 15.0,
            )
        )
        await session.commit()

    resp = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert resp.status_code == 409, resp.text
    assert "limit" in resp.json()["error"]["message"].lower()


async def test_clock_out_caps_wages_at_the_limit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:

    await client.get("/api/v1/riders/me", headers=auth_headers)
    uid = uuid.UUID(await _user_id(client, auth_headers))
    cap = get_settings().max_shift_hours
    # An open shift that's been running well past the cap (rider left it on).
    async with sessionmaker() as session:
        session.add(
            RiderShift(
                user_id=uid,
                started_at=datetime.now(UTC) - timedelta(hours=cap + 3),
                ended_at=None,
                hourly_rate=15.0,
                earnings=0.0,
            )
        )
        await session.commit()

    resp = await client.post("/api/v1/riders/shifts/clock-out", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    # Paid for the cap, not the full (cap + 3) hours it ran.
    assert resp.json()["earnings"] == round(cap * 15.0, 2)


async def test_active_shift_reports_auto_clock_out_time(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await client.get("/api/v1/riders/me", headers=auth_headers)
    await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)

    active = await client.get("/api/v1/riders/shifts/active", headers=auth_headers)
    assert active.status_code == 200, active.text
    body = active.json()
    assert body["must_end_by"] is not None
    assert body["must_end_by"] > body["started_at"]


async def test_over_cap_rider_cannot_go_online(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    _no_verification: None,
) -> None:
    await client.get("/api/v1/riders/me", headers=auth_headers)  # hourly rider row
    uid = uuid.UUID(await _user_id(client, auth_headers))
    await _seed_full_day_shift(sessionmaker, uid)

    online = await client.post(
        "/api/v1/riders/online",
        headers=auth_headers,
        json={"is_online": True, "current_lat": _PICKUP[0], "current_lng": _PICKUP[1]},
    )
    assert online.status_code == 409, online.text
    assert online.json()["error"]["details"]["reason"] == "hour_limit_reached"

    # Going *offline* is always allowed, even over the cap.
    offline = await client.post(
        "/api/v1/riders/online", headers=auth_headers, json={"is_online": False}
    )
    assert offline.status_code == 200, offline.text


async def test_dispatch_skips_a_rider_over_the_cap(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    # Sender books a delivery.
    booking = {
        "pickup_address": "Osu, Accra",
        "pickup_lat": _PICKUP[0],
        "pickup_lng": _PICKUP[1],
        "dropoff_address": "East Legon, Accra",
        "dropoff_lat": 5.6360,
        "dropoff_lng": -0.1530,
        "package_size": "small",
        "recipient_name": "Ama",
        "recipient_phone": "+233209876543",
        "payment_method": "cash",
    }
    created = (
        await client.post("/api/v1/deliveries", json=booking, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])

    # A single nearby rider, online but over their fatigue cap.
    rider_headers = await _auth(client, "+233240000900")
    rider_id = uuid.UUID(await _user_id(client, rider_headers))
    await _seed_full_day_shift(sessionmaker, rider_id)
    settings = get_settings()
    await RiderLocationStore(
        fake_redis, presence_ttl_s=settings.rider_presence_ttl_s
    ).heartbeat(rider_id, *_PICKUP)

    async with sessionmaker() as session:
        svc = build_dispatch_service(session, fake_redis, settings, _NoopDispatcher())
        await svc.dispatch(did)
        await session.commit()

    # The over-cap rider was skipped — no offer was made and the delivery is
    # still waiting for a rider.
    offers = OfferStore(fake_redis, state_ttl_s=settings.dispatch_deadline_s + 60)
    assert await offers.get_offer(did) is None
    assert await offers.get_rider_offer(rider_id) is None
    still = await client.get(f"/api/v1/deliveries/{did}", headers=auth_headers)
    assert still.json()["status"] == "pending"


async def test_admin_toggles_launch_hourly_pay_globally(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await client.get("/api/v1/riders/me", headers=auth_headers)  # ensure rider row

    # On by default, at the configured rate.
    settings = await client.get("/api/v1/admin/settings", headers=_ADMIN)
    assert settings.status_code == 200, settings.text
    assert settings.json()["hourly_pay_enabled"] is True
    assert settings.json()["hourly_rate"] == get_settings().launch_hourly_rate

    # A shift can be clocked while it's on.
    ci = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert ci.status_code == 201, ci.text
    await client.post("/api/v1/riders/shifts/clock-out", headers=auth_headers)

    # Operator turns the incentive off platform-wide.
    off = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"hourly_pay_enabled": False}
    )
    assert off.status_code == 200, off.text
    assert off.json()["hourly_pay_enabled"] is False

    # Now no one can clock a shift — everyone's on per-delivery.
    blocked = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text
    assert blocked.json()["error"]["details"]["reason"] == "hourly_pay_disabled"


async def test_admin_can_change_the_hourly_rate(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await client.get("/api/v1/riders/me", headers=auth_headers)
    upd = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"hourly_rate": 20.0}
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["hourly_rate"] == 20.0

    # A new shift captures the current platform rate.
    shift = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert shift.json()["hourly_rate"] == 20.0
