"""Onboarding walkthroughs + the rider first-ride congratulations.

The sender "how to send" and rider "how to cash out" coach marks are remembered
server-side; a rider's first completed delivery fires a congratulations that
also flips the flag cueing the cash-out walkthrough.
"""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.riders.location_store import RiderLocationStore

_PICKUP = (5.5560, -0.1820)
_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": _PICKUP[0],
    "pickup_lng": _PICKUP[1],
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
}


class _NoopDispatcher:
    def enqueue_dispatch(self, *a, **k) -> None: ...
    def schedule_timeout(self, *a, **k) -> None: ...


async def test_walkthrough_flags_are_remembered(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    initial = await client.get("/api/v1/users/me/onboarding", headers=auth_headers)
    assert initial.status_code == 200, initial.text
    assert initial.json() == {
        "sender_walkthrough_seen": False,
        "rider_cashout_walkthrough_seen": False,
        "rider_first_ride_celebrated": False,
    }

    done = await client.post(
        "/api/v1/users/me/onboarding/sender_send", headers=auth_headers
    )
    assert done.status_code == 200, done.text
    assert done.json()["sender_walkthrough_seen"] is True

    # The flag also rides along on the profile.
    me = await client.get("/api/v1/users/me", headers=auth_headers)
    assert me.json()["sender_walkthrough_seen"] is True


async def test_unknown_walkthrough_is_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post(
        "/api/v1/users/me/onboarding/does_not_exist", headers=auth_headers
    )
    assert resp.status_code == 422, resp.text


async def test_first_completed_ride_congratulates_the_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])  # self-assign the booking's own user

    settings = get_settings()
    await RiderLocationStore(
        fake_redis, presence_ttl_s=settings.rider_presence_ttl_s
    ).heartbeat(rider, *_PICKUP)
    async with sessionmaker() as session:
        svc = build_dispatch_service(session, fake_redis, settings, _NoopDispatcher())
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    for status in ("picked_up", "in_transit", "delivered"):
        r = await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )
        assert r.status_code == 200, r.text

    # A milestone congratulations landed in the rider's inbox…
    inbox = (await client.get("/api/v1/notifications", headers=auth_headers)).json()
    milestones = [n for n in inbox["items"] if n["type"] == "milestone"]
    assert len(milestones) == 1
    assert "first" in milestones[0]["title"].lower()

    # …and the flag that cues the cash-out walkthrough is set.
    onboarding = (
        await client.get("/api/v1/users/me/onboarding", headers=auth_headers)
    ).json()
    assert onboarding["rider_first_ride_celebrated"] is True
