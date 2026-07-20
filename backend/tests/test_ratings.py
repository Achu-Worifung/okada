"""Tests for persisted delivery ratings (sender rates the rider)."""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.riders.location_store import RiderLocationStore

PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820

_BOOKING = {
    "pickup_address": "Osu, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "paystack",
}


class _NoopDispatcher:
    def enqueue_dispatch(self, *a, **k) -> None: ...
    def schedule_timeout(self, *a, **k) -> None: ...


async def _delivered_job(
    client: AsyncClient,
    headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> uuid.UUID:
    """Book a delivery, assign the caller as its rider, and run it to delivered."""
    settings = get_settings()
    created = (await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])  # caller is both sender and rider here
    await RiderLocationStore(
        fake_redis, presence_ttl_s=settings.rider_presence_ttl_s
    ).heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = build_dispatch_service(session, fake_redis, settings, _NoopDispatcher())
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()
    for status in ("picked_up", "in_transit", "delivered"):
        res = await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=headers,
        )
        assert res.status_code == 200, res.text
    return did


async def test_rate_delivered_delivery_persists_and_upserts(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    did = await _delivered_job(client, auth_headers, fake_redis, sessionmaker)

    rated = await client.post(
        f"/api/v1/deliveries/{did}/rating",
        json={"stars": 5, "comment": "Fast and friendly"},
        headers=auth_headers,
    )
    assert rated.status_code == 200, rated.text
    assert rated.json()["stars"] == 5
    assert rated.json()["comment"] == "Fast and friendly"

    # Re-rating overwrites in place (one rating per delivery).
    again = await client.post(
        f"/api/v1/deliveries/{did}/rating",
        json={"stars": 4},
        headers=auth_headers,
    )
    assert again.status_code == 200, again.text
    assert again.json()["stars"] == 4


async def test_rider_earnings_reflects_completed_and_rated_jobs(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    did = await _delivered_job(client, auth_headers, fake_redis, sessionmaker)
    await client.post(
        f"/api/v1/deliveries/{did}/rating", json={"stars": 5}, headers=auth_headers
    )

    res = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["deliveries_completed"] == 1
    assert body["total_earned"] > 0
    assert body["average_rating"] == 5.0
    assert body["rating_count"] == 1
    assert len(body["deliveries"]) == 1
    assert body["deliveries"][0]["id"] == str(did)


async def test_rider_earnings_empty_for_new_rider(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["deliveries_completed"] == 0
    assert body["total_earned"] == 0
    assert body["average_rating"] is None
    assert body["deliveries"] == []


async def test_cannot_rate_before_delivered(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    res = await client.post(
        f"/api/v1/deliveries/{created['id']}/rating",
        json={"stars": 5},
        headers=auth_headers,
    )
    assert res.status_code == 409


async def test_stars_out_of_range_rejected(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    did = await _delivered_job(client, auth_headers, fake_redis, sessionmaker)
    res = await client.post(
        f"/api/v1/deliveries/{did}/rating",
        json={"stars": 6},
        headers=auth_headers,
    )
    assert res.status_code == 422
