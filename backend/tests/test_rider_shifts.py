"""Launch hourly pay — rider shift clock-in/out, wages, and the pay-mode switch.

New riders onboard in HOURLY mode (the launch default), clock shifts, and the
wages fold into their withdrawable balance. An operator flips a rider to
per-delivery from the admin console, after which they no longer clock shifts.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.riders.models import RiderShift

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _user_id(client: AsyncClient, headers: dict[str, str]) -> str:
    return (await client.get("/api/v1/users/me", headers=headers)).json()["id"]


async def test_new_rider_defaults_to_hourly(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    me = await client.get("/api/v1/riders/me", headers=auth_headers)
    assert me.status_code == 200, me.text
    assert me.json()["pay_mode"] == "hourly"
    assert me.json()["hourly_rate"] == get_settings().launch_hourly_rate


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
    import uuid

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
    assert body["available_balance"] == 30.0


async def test_clock_in_blocked_after_daily_hour_limit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    import uuid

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
    import uuid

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


async def test_admin_switch_to_per_delivery_stops_shifts(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    # Become a rider so the admin driver lookup finds the row.
    await client.patch(
        "/api/v1/users/me", headers=auth_headers, json={"role": "rider", "name": "Kofi"}
    )
    await client.get("/api/v1/riders/me", headers=auth_headers)  # ensure rider row
    uid = await _user_id(client, auth_headers)

    switched = await client.patch(
        f"/api/v1/admin/drivers/{uid}/pay",
        headers=_ADMIN,
        json={"pay_mode": "per_delivery"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["pay_mode"] == "per_delivery"
    assert switched.json()["hourly_rate"] is None

    # Per-delivery riders don't clock shifts.
    blocked = await client.post("/api/v1/riders/shifts/clock-in", headers=auth_headers)
    assert blocked.status_code == 409, blocked.text
