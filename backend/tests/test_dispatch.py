"""Tests for the driver-matching / dispatch pipeline.

Presence + nearby run through the HTTP API; the dispatch state machine is driven
directly against :class:`DispatchService` with a fake Redis and a recording
dispatcher (so we can assert what would have been re-enqueued without a broker).
"""
from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import DeliveryCreate
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.dispatch.offer_store import OfferStore, _offer_key
from app.modules.dispatch.service import DispatchService
from app.modules.enums import DeliveryStatus
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.service import PaymentService
from app.modules.pricing.service import PricingService
from app.modules.riders.location_store import RiderLocationStore, _available_key, _presence_key
from app.modules.riders.models import Rider
from app.modules.riders.repository import RiderRepository
from app.modules.tracking.broadcaster import get_broadcaster, rider_channel
from app.modules.users.repository import UserRepository
from app.providers.maps.factory import build_geo_provider
from app.providers.payments_paystack.factory import build_paystack_provider
from tests.conftest import TEST_PHONE

# Pickup coordinates match the booking below (Osu, Accra).
PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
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


async def _create_delivery(client: AsyncClient, headers: dict[str, str]) -> uuid.UUID:
    response = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert response.status_code == 201, response.text
    return uuid.UUID(response.json()["id"])


async def _put_rider_online(redis, settings, lat: float, lng: float) -> uuid.UUID:
    user_id = uuid.uuid4()
    store = RiderLocationStore(
        redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )
    await store.heartbeat(user_id, lat, lng)
    return user_id


async def _put_rider_backgrounded(redis, settings, lat: float, lng: float) -> uuid.UUID:
    """A rider who heartbeated, then backgrounded the app: their live presence key
    has aged out, but they're still inside the availability grace window."""
    user_id = await _put_rider_online(redis, settings, lat, lng)
    await redis.delete(_presence_key(user_id))  # heartbeat stopped; live TTL lapsed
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
    # Position is coarsened for privacy, so the reported distance is to the
    # snapped point (within a grid cell of the true ~0 distance), not exactly 0.
    assert body[0]["distance_km"] < 0.3


async def test_nearby_position_is_coarsened_and_stable(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    from app.modules.riders.privacy import snap_position

    await client.post(
        "/api/v1/riders/location",
        json={"lat": PICKUP_LAT, "lng": PICKUP_LNG},
        headers=auth_headers,
    )

    async def fetch(from_lat: float, from_lng: float) -> dict:
        res = await client.get(
            "/api/v1/riders/nearby",
            params={"lat": from_lat, "lng": from_lng, "radius_km": 5},
            headers=auth_headers,
        )
        return res.json()[0]

    got = await fetch(PICKUP_LAT, PICKUP_LNG)
    # The exposed position is the snapped grid point, not the exact fix…
    assert (got["lat"], got["lng"]) != (PICKUP_LAT, PICKUP_LNG)
    slat, slng = snap_position(PICKUP_LAT, PICKUP_LNG)
    assert abs(got["lat"] - slat) < 1e-9 and abs(got["lng"] - slng) < 1e-9
    # …but stays within ~one grid cell of the truth.
    assert abs(got["lat"] - PICKUP_LAT) < 0.003
    assert abs(got["lng"] - PICKUP_LNG) < 0.003

    # Query-independent: asking from a different point yields the SAME fuzzed
    # position (so it can't be triangulated back to the real one).
    other = await fetch(PICKUP_LAT + 0.03, PICKUP_LNG + 0.03)
    assert (other["lat"], other["lng"]) == (got["lat"], got["lng"])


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


async def test_nearby_falls_back_when_routing_provider_unavailable(
    client: AsyncClient, auth_headers: dict[str, str], fake_redis
) -> None:
    """If the maps provider errors out, /nearby still responds (straight-line ETA)."""
    from app.core.deps import get_geo_provider
    from app.core.exceptions import ProviderError
    from app.main import app

    settings = get_settings()
    await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    class BrokenGeoProvider:
        async def distance_km_many(self, origin, destinations):
            raise ProviderError("routing provider is down")

    app.dependency_overrides[get_geo_provider] = lambda: BrokenGeoProvider()
    try:
        res = await client.get(
            "/api/v1/riders/nearby",
            params={"lat": PICKUP_LAT, "lng": PICKUP_LNG, "radius_km": 3},
            headers=auth_headers,
        )
    finally:
        app.dependency_overrides.pop(get_geo_provider, None)

    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body) == 1
    assert body[0]["eta_min"] >= 1
    # The rider sits on the caller's own point, so the only distance left is the
    # privacy snap displacing them by up to half a grid cell on each axis
    # (~0.14 km diagonal at the 200 m grid).
    assert body[0]["distance_km"] < 0.3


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


async def test_offer_replay_populated_on_dispatch_cleared_on_accept(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A rider reconnecting to /ws/rider needs the offer replayed — verify the
    reverse index (rider -> offer) that makes that possible."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    offers = OfferStore(fake_redis, state_ttl_s=999)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)

        replay = await offers.get_rider_offer(rider)
        assert replay is not None
        assert replay["type"] == "offer"
        assert replay["delivery_id"] == str(did)

        await svc.accept(did, rider)
        await session.commit()

    assert await offers.get_rider_offer(rider) is None


async def test_offer_replay_cleared_on_decline(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    offers = OfferStore(fake_redis, state_ttl_s=999)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        assert await offers.get_rider_offer(rider) is not None
        await svc.decline(did, rider)
        await session.commit()

    assert await offers.get_rider_offer(rider) is None


async def test_offer_replay_cleared_on_timeout(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    offers = OfferStore(fake_redis, state_ttl_s=999)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        assert await offers.get_rider_offer(rider) is not None
        await svc.handle_timeout(did, rider)
        await session.commit()

    assert await offers.get_rider_offer(rider) is None


async def test_current_offer_returns_outstanding_offer(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A notification tap can land on the rider screen after the live offer
    frame was published (or before the socket is up). The rider must be able to
    fetch the outstanding offer over HTTP so the accept sheet still appears."""
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])  # the authenticated user plays the rider
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        await _service(session, fake_redis, RecordingDispatcher(), settings).dispatch(did)
        await session.commit()

    res = await client.get("/api/v1/riders/offers/current", headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["type"] == "offer"
    assert body["delivery_id"] == str(did)
    assert body["pickup"]["address"] == _BOOKING["pickup_address"]
    # The window reported is the *remaining* time (offer TTL minus grace), so it
    # never exceeds the full accept window and is still positive when live.
    assert 0 < body["expires_in_s"] <= settings.dispatch_offer_timeout_s


async def test_current_offer_404_when_none(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.get("/api/v1/riders/offers/current", headers=auth_headers)
    assert res.status_code == 404


async def test_current_offer_gone_after_accept(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Once the rider has won the job there's no outstanding offer to re-present."""
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    res = await client.get("/api/v1/riders/offers/current", headers=auth_headers)
    assert res.status_code == 404


async def test_booking_enqueues_dispatch_only_after_commit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The dispatch task must not be announced before the booking commits — the
    Celery worker opens its own session, so an early enqueue lets it read the
    delivery as absent and silently drop it (stranded in PENDING forever)."""
    settings = get_settings()
    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        sender = await UserRepository(session).get_by_phone(TEST_PHONE)
        assert sender is not None
        service = DeliveryService(
            repository=DeliveryRepository(session),
            pricing=PricingService(settings),
            geo=build_geo_provider(settings),
            payments=PaymentService(
                repository=PaymentRepository(session),
                paystack=build_paystack_provider(settings),
            ),
            broadcaster=get_broadcaster(),
            dispatcher=disp,
        )
        delivery = await service.create(sender, DeliveryCreate(**_BOOKING))
        # Still inside the transaction: nothing may be enqueued yet.
        assert disp.dispatches == []
        await session.commit()

    assert disp.dispatches == [(delivery.id, 0)]


async def test_timeout_recovers_when_offer_key_expired_early(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """If the offer key's TTL lapses before the timeout task runs (early expiry,
    worker backlog), the delivery is still PENDING with no further task
    scheduled — the timeout handler must re-dispatch, not early-return."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    offers = OfferStore(fake_redis, state_ttl_s=999)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        # Simulate the key expiring before the timeout task observed it.
        await fake_redis.delete(_offer_key(did))
        await svc.handle_timeout(did, rider)
        await session.commit()

    assert rider in await offers.get_tried(did)
    assert disp.dispatches, "delivery must be re-dispatched, not stranded"


async def test_timeout_after_accept_does_not_redispatch(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A timeout landing after the rider already won must stay a no-op."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)  # clears the offer key via cleanup
        await svc.handle_timeout(did, rider)
        await session.commit()

    assert disp.dispatches == []


async def test_offer_key_outlives_timeout_countdown(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The offer key needs slack beyond the countdown so the timeout task always
    observes it — equal TTLs let the key expire ~ms before the task fires."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        await _service(session, fake_redis, disp, settings).dispatch(did)
        await session.commit()

    assert await fake_redis.ttl(_offer_key(did)) > settings.dispatch_offer_timeout_s
    # The rider-facing countdown itself is unchanged.
    assert disp.timeouts[0][2] == settings.dispatch_offer_timeout_s


async def test_cancel_notifies_assigned_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Sender cancel must reach the assigned rider — they aren't on the sender's
    tracking channel, so a direct push to rider:{id} is the only way they'd know."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_online(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, disp, settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    async with get_broadcaster().subscribe_channel(rider_channel(rider)) as queue:
        cancelled = await client.post(
            f"/api/v1/deliveries/{did}/cancel", headers=auth_headers
        )
        assert cancelled.status_code == 200, cancelled.text
        frame = await asyncio.wait_for(queue.get(), timeout=2)

    assert frame == {"type": "cancel", "delivery_id": str(did)}


async def test_rider_active_delivery_endpoint(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A cold-restarted rider app can refetch its active job instead of relying
    on the in-memory router `extra` handed off at accept time."""
    settings = get_settings()
    created = (
        await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    ).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])  # the authenticated user plays the rider
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    active = await client.get("/api/v1/riders/deliveries/active", headers=auth_headers)
    assert active.status_code == 200, active.text
    assert active.json()["id"] == str(did)


async def test_rider_active_delivery_404_when_none(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.get("/api/v1/riders/deliveries/active", headers=auth_headers)
    assert response.status_code == 404


async def test_rider_earnings_and_history(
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
    rider = uuid.UUID(created["sender_id"])
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = _service(session, fake_redis, RecordingDispatcher(), settings)
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()

    for status in ("picked_up", "in_transit", "delivered"):
        res = await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )
        assert res.status_code == 200, res.text

    history = await client.get("/api/v1/riders/deliveries", headers=auth_headers)
    assert history.status_code == 200
    assert [d["id"] for d in history.json()] == [str(did)]

    earnings = await client.get("/api/v1/riders/earnings", headers=auth_headers)
    assert earnings.status_code == 200
    body = earnings.json()
    assert body["completed_deliveries"] == 1
    assert body["total_earned"] == pytest.approx(created["total_fare"])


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


# ----- presence reconciliation (rider closed the app) ------------------------


async def _seed_online_rider(
    sessionmaker: async_sessionmaker[AsyncSession], *, went_online_s_ago: int
) -> uuid.UUID:
    """A rider flagged online in Postgres, with no presence key in Redis."""
    user_id = uuid.uuid4()
    async with sessionmaker() as session:
        session.add(
            Rider(
                user_id=user_id,
                is_online=True,
                updated_at=datetime.now(UTC) - timedelta(seconds=went_online_s_ago),
            )
        )
        await session.commit()
    return user_id


async def _is_online(
    sessionmaker: async_sessionmaker[AsyncSession], user_id: uuid.UUID
) -> bool:
    async with sessionmaker() as session:
        rider = await RiderRepository(session).get_by_user(user_id)
        assert rider is not None
        return rider.is_online


async def test_reaper_marks_vanished_rider_offline(
    fake_redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """A rider who force-quits never sends `is_online: false`. Their presence key
    ages out on its own, but the DB flag would stay true forever and keep them in
    the admin dashboard's online count — the reaper must clear it."""
    settings = get_settings()
    user_id = await _seed_online_rider(sessionmaker, went_online_s_ago=600)

    async with sessionmaker() as session:
        await _service(session, fake_redis, RecordingDispatcher(), settings).reap_stale_riders()
        await session.commit()

    assert await _is_online(sessionmaker, user_id) is False


async def test_reaper_leaves_heartbeating_rider_online(
    fake_redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """A rider still heartbeating keeps their flag, however long they've been on."""
    settings = get_settings()
    user_id = await _seed_online_rider(sessionmaker, went_online_s_ago=600)
    store = RiderLocationStore(fake_redis, presence_ttl_s=settings.rider_presence_ttl_s)
    await store.heartbeat(user_id, PICKUP_LAT, PICKUP_LNG)

    async with sessionmaker() as session:
        await _service(session, fake_redis, RecordingDispatcher(), settings).reap_stale_riders()
        await session.commit()

    assert await _is_online(sessionmaker, user_id) is True


async def test_reaper_spares_rider_who_just_went_online(
    fake_redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Going online and the first heartbeat are two round-trips. A reap landing in
    between must not knock the rider straight back offline."""
    settings = get_settings()
    user_id = await _seed_online_rider(sessionmaker, went_online_s_ago=0)

    async with sessionmaker() as session:
        await _service(session, fake_redis, RecordingDispatcher(), settings).reap_stale_riders()
        await session.commit()

    assert await _is_online(sessionmaker, user_id) is True


# ----- backgrounded rider grace window ---------------------------------------


async def test_nearby_includes_backgrounded_rider_within_grace(fake_redis) -> None:
    """A rider whose heartbeat stopped (app backgrounded) is still nearby-eligible
    while their availability window is alive, so dispatch can reach them."""
    settings = get_settings()
    user_id = await _put_rider_backgrounded(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )

    assert await store.is_online(user_id) is False
    assert await store.is_available(user_id) is True
    nearby = await store.nearby(PICKUP_LAT, PICKUP_LNG, radius_km=3, limit=10)
    assert [r.user_id for r in nearby] == [user_id]


async def test_dispatch_offers_backgrounded_rider(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The whole point: a backgrounded-but-available rider still gets the offer
    (and thus the push that wakes them)."""
    settings = get_settings()
    did = await _create_delivery(client, auth_headers)
    rider = await _put_rider_backgrounded(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)

    disp = RecordingDispatcher()
    async with sessionmaker() as session:
        await _service(session, fake_redis, disp, settings).dispatch(did)
        await session.commit()

    assert await OfferStore(fake_redis, state_ttl_s=999).get_offer(did) == rider


async def test_position_none_for_backgrounded_rider(fake_redis) -> None:
    """The live tracking dot stays strict: a backgrounded rider's last fix is not
    served as their current position, even while they remain offer-eligible."""
    settings = get_settings()
    user_id = await _put_rider_backgrounded(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )

    assert await store.position(user_id) is None


async def test_reaper_leaves_backgrounded_rider_online(
    fake_redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """A rider inside the grace window keeps their flag and GEO membership, so the
    admin online count and dispatch agree they're still working."""
    settings = get_settings()
    user_id = await _seed_online_rider(sessionmaker, went_online_s_ago=600)
    await _put_rider_backgrounded(fake_redis, settings, PICKUP_LAT, PICKUP_LNG)
    # Re-key the availability window onto the seeded DB rider.
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )
    await store.heartbeat(user_id, PICKUP_LAT, PICKUP_LNG)
    await fake_redis.delete(_presence_key(user_id))

    async with sessionmaker() as session:
        removed = await _service(
            session, fake_redis, RecordingDispatcher(), settings
        ).reap_stale_riders()
        await session.commit()

    assert removed == 0
    assert await _is_online(sessionmaker, user_id) is True


async def test_reaper_drops_rider_after_grace_window(
    fake_redis, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Once availability also lapses, the rider is reaped from GEO and marked
    offline — the grace window is bounded, not indefinite."""
    settings = get_settings()
    user_id = await _seed_online_rider(sessionmaker, went_online_s_ago=600)
    store = RiderLocationStore(
        fake_redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )
    await store.heartbeat(user_id, PICKUP_LAT, PICKUP_LNG)
    # Both windows gone: heartbeat stopped long enough ago to age fully out.
    await fake_redis.delete(_presence_key(user_id), _available_key(user_id))

    async with sessionmaker() as session:
        removed = await _service(
            session, fake_redis, RecordingDispatcher(), settings
        ).reap_stale_riders()
        await session.commit()

    assert removed == 1
    assert await _is_online(sessionmaker, user_id) is False
