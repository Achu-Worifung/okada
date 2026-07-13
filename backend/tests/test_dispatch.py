"""Tests for the driver-matching / dispatch pipeline.

Presence + nearby run through the HTTP API; the dispatch state machine is driven
directly against :class:`DispatchService` with a fake Redis and a recording
dispatcher (so we can assert what would have been re-enqueued without a broker).
"""
from __future__ import annotations

import asyncio
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.dispatch.offer_store import OfferStore
from app.modules.dispatch.service import DispatchService
from app.modules.enums import DeliveryStatus
from app.modules.riders.location_store import RiderLocationStore
from app.modules.tracking.broadcaster import get_broadcaster

# Pickup coordinates match the booking below (Osu, Accra).
PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "payment_method": "cash",
    "packages": [
        {
            "dropoff_address": "East Legon — A&C Mall, Accra",
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
            "package_size": "small",
            "recipient_name": "Ama Mensah",
            "recipient_phone": "+233209876543",
        }
    ],
}

_MULTI_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "payment_method": "cash",
    "packages": [
        {
            "dropoff_address": "East Legon — A&C Mall, Accra",
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
            "package_size": "small",
            "recipient_name": "Ama Mensah",
            "recipient_phone": "+233209876543",
        },
        {
            "dropoff_address": "Airport Residential Area, Accra",
            "dropoff_lat": 5.6050,
            "dropoff_lng": -0.1710,
            "package_size": "medium",
            "recipient_name": "Kwame Owusu",
            "recipient_phone": "+233209876544",
        },
    ],
}


class RecordingDispatcher:
    """Captures what the service would enqueue instead of hitting a broker."""

    def __init__(self) -> None:
        self.dispatches: list[tuple[uuid.UUID, float]] = []
        self.timeouts: list[tuple[uuid.UUID, uuid.UUID, float]] = []

    def enqueue_dispatch(self, delivery_id, *, countdown=0, eta=None) -> None:
        self.dispatches.append((delivery_id, countdown))

    def schedule_timeout(self, delivery_id, rider_id, *, countdown) -> None:
        self.timeouts.append((delivery_id, rider_id, countdown))


async def _create_delivery(
    client: AsyncClient, headers: dict[str, str], booking: dict = _BOOKING
) -> uuid.UUID:
    response = await client.post("/api/v1/deliveries", json=booking, headers=headers)
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def _put_rider_online(redis, settings, lat: float, lng: float) -> uuid.UUID:
    user_id = uuid.uuid4()
    store = RiderLocationStore(redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(user_id, lat, lng)
    return user_id


def _service(
    session: AsyncSession, redis, dispatcher: RecordingDispatcher, settings
) -> DispatchService:
    return build_dispatch_service(session, redis, settings, dispatcher)


# ----- presence / nearby (API) ----------------------------------------------


async def test_location_heartbeat_then_nearby(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    hb = await client.post(
        "/api/v1/riders/location",
        json={"lat": PICKUP_LAT, "lng": PICKUP_LNG},
        headers=auth_headers,
    )
    assert hb.status_code == 204, hb.text

    res = await client.get(
        "/api/v1/riders/nearby",
        params={"lat": PICKUP_LAT, "lng": PICKUP_LNG, "radius_km": 3},
        headers=auth_headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1
    assert body[0]["eta_min"] >= 1
    assert body[0]["distance_km"] < 0.1


async def test_nearby_orders_by_distance(
    client: AsyncClient, auth_headers: dict[str, str], fake_redis
) -> None:
    settings = get_settings()
    near = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    far = await _put_rider_online(fake_redis, settings, PICKUP_LAT + 0.02, PICKUP_LNG)

    res = await client.get(
        "/api/v1/riders/nearby",
        params={"lat": PICKUP_LAT, "lng": PICKUP_LNG, "radius_km": 10},
        headers=auth_headers,
    )
    ids = [r["user_id"] for r in res.json()]
    assert ids == [str(near), str(far)]


# ----- dispatch state machine (direct) --------------------------------------


async def test_dispatch_offers_nearest_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    nearest = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    await _put_rider_online(fake_redis, settings, PICKUP_LAT + 0.03, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        await _service(session, fake_redis, disp, settings).dispatch(did)
        await session.commit()

    offers = OfferStore(fake_redis, state_ttl_s=999)
    assert await offers.get_offer(did) == nearest
    # A timeout was scheduled for the offered rider.
    assert disp.timeouts and disp.timeouts[0][1] == nearest


async def test_accept_assigns_rider_and_advances(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        delivery = await svc.accept(did, rider)
        await session.commit()

    assert delivery.status is DeliveryStatus.ACCEPTED
    assert delivery.rider_id == rider
    # Offer state is cleaned up once won.
    assert await OfferStore(fake_redis, state_ttl_s=999).get_offer(did) is None

    fetched = await client.get(f"/api/v1/deliveries/{did}", headers=auth_headers)
    assert fetched.json()["status"] == "accepted"
    assert fetched.json()["rider_id"] == str(rider)


async def test_only_one_rider_can_win_an_offer(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    offered = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    other = uuid.uuid4()

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        # A rider who wasn't offered the job cannot claim it.
        with pytest.raises(ConflictError):
            await svc.accept(did, other)
        # The offered rider wins; a second attempt then conflicts.
        await svc.accept(did, offered)
        await session.commit()
        with pytest.raises(ConflictError):
            await svc.accept(did, offered)


async def test_decline_moves_to_next_candidate(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    first = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    second = await _put_rider_online(fake_redis, settings, PICKUP_LAT + 0.01, PICKUP_LNG)

    offers = OfferStore(fake_redis, state_ttl_s=999)
    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        assert await offers.get_offer(did) == first
        await svc.decline(did, first)
        # Declining re-enqueues dispatch and records the rider as tried.
        assert disp.dispatches
        assert first in await offers.get_tried(did)
        await svc.dispatch(did)  # the re-enqueued run
        await session.commit()

    assert await offers.get_offer(did) == second


async def test_no_riders_widens_radius(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)  # no riders online

    offers = OfferStore(fake_redis, state_ttl_s=999)
    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        await _service(session, fake_redis, disp, settings).dispatch(did)
        await session.commit()

    assert await offers.get_offer(did) is None
    # Radius widened by one step and a backoff retry was enqueued.
    expected_radius = settings.dispatch_radius_km + settings.dispatch_radius_step_km
    assert await offers.get_radius(did) == expected_radius
    assert disp.dispatches and disp.dispatches[0][1] == settings.dispatch_retry_backoff_s


async def test_deadline_expires_delivery(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    # deadline 0 → any positive age gives up immediately.
    settings = get_settings().model_copy(update={"dispatch_deadline_s": 0})
    did = await _create_delivery(client, auth_headers)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        await _service(session, fake_redis, disp, settings).dispatch(did)
        await session.commit()

    fetched = await client.get(f"/api/v1/deliveries/{did}", headers=auth_headers)
    assert fetched.json()["status"] == "expired"


async def test_rider_heartbeat_feeds_live_location(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    # Assign the authenticated user as the rider on this delivery.
    rider = uuid.UUID(created["sender_id"])
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    # A heartbeat while on the job pushes a live-location frame to the sender.
    async with get_broadcaster().subscribe(did) as queue:
        hb = await client.post(
            "/api/v1/riders/location",
            json={"lat": 5.60, "lng": -0.19},
            headers=auth_headers,
        )
        assert hb.status_code == 204, hb.text
        frame = await asyncio.wait_for(queue.get(), timeout=2)

    assert frame["type"] == "location"
    assert frame["lat"] == 5.60 and frame["lng"] == -0.19


async def test_assigned_rider_advances_delivery(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])  # the authenticated user is the rider
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    advanced = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "picked_up"},
        headers=auth_headers,
    )
    assert advanced.status_code == 200, advanced.text
    assert advanced.json()["status"] == "picked_up"
    # Picking up hands the rider every package at once.
    assert advanced.json()["packages"][0]["status"] == "in_transit"
    assert advanced.json()["packages"][0]["stops_away"] == 0


async def test_multi_package_delivery_tracks_each_stop(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A sender who books several items on one okada sees each package's own
    progress ("N stops away"), and the trip only completes once every item is
    delivered."""
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_MULTI_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    first_id, second_id = (p["id"] for p in created["packages"])
    rider = uuid.UUID(created["sender_id"])  # the authenticated user is the rider
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    picked_up = (
        await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": "picked_up"},
            headers=auth_headers,
        )
    ).json()
    stops = {p["id"]: p["stops_away"] for p in picked_up["packages"]}
    assert stops[first_id] == 0
    assert stops[second_id] == 1

    trying_to_close_trip = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert trying_to_close_trip.status_code == 409  # items still out

    after_first = (
        await client.post(
            f"/api/v1/riders/deliveries/{did}/packages/{first_id}/status",
            json={"status": "delivered"},
            headers=auth_headers,
        )
    ).json()
    assert after_first["status"] == "picked_up"  # trip still open, one item left
    stops = {p["id"]: p["stops_away"] for p in after_first["packages"]}
    assert stops[first_id] == 0  # delivered — no stops remain for it
    assert stops[second_id] == 0  # now the next stop

    after_second = (
        await client.post(
            f"/api/v1/riders/deliveries/{did}/packages/{second_id}/status",
            json={"status": "delivered"},
            headers=auth_headers,
        )
    ).json()
    assert after_second["status"] == "delivered"  # trip auto-completes
    assert after_second["payment_status"] == "paid"
    assert all(p["status"] == "delivered" for p in after_second["packages"])


async def test_non_assigned_rider_cannot_advance(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    # The caller is not this delivery's rider (rider_id is still null).
    forbidden = await client.post(
        f"/api/v1/riders/deliveries/{created['id']}/status",
        json={"status": "picked_up"},
        headers=auth_headers,
    )
    assert forbidden.status_code == 403


async def test_demo_status_shim_blocked_outside_debug(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    from app.core.config import Settings
    from app.core.config import get_settings as _get_settings
    from app.main import app

    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()

    app.dependency_overrides[_get_settings] = lambda: Settings(debug=False)
    try:
        blocked = await client.post(
            f"/api/v1/deliveries/{created['id']}/status",
            json={"status": "accepted"},
            headers=auth_headers,
        )
    finally:
        app.dependency_overrides.pop(_get_settings, None)
    assert blocked.status_code == 403
