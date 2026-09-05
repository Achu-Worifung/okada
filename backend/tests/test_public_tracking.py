"""Tests for the public (unauthenticated) package-tracking endpoint.

The tracking-link view must show progress while withholding the private data on
the delivery record — no phone numbers, no fare, no handover code. These tests
pin both halves of that contract.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.riders.location_store import RiderLocationStore
from app.modules.users.repository import UserRepository
from tests.conftest import DEV_CODE

RIDER_PHONE = "+233201112222"
# Somewhere between the pickup and the drop — a plausible mid-trip fix.
RIDER_LAT, RIDER_LNG = 5.5900, -0.1700

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "package_description": "Documents and a phone charger",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "paystack",
}


async def _create(client: AsyncClient, headers: dict[str, str]) -> dict:
    response = await client.post("/api/v1/deliveries", json=_BOOKING, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def _rider_user_id(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> uuid.UUID:
    """Sign a rider up and return their user id (also the dispatch/GEO key)."""
    await client.post("/api/v1/auth/otp/request", json={"phone": RIDER_PHONE})
    await client.post(
        "/api/v1/auth/otp/verify", json={"phone": RIDER_PHONE, "code": DEV_CODE}
    )
    async with sessionmaker() as session:
        user = await UserRepository(session).get_by_phone(RIDER_PHONE)
        assert user is not None
        return user.id


async def _accept(
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
    delivery_id: uuid.UUID,
    rider_id: uuid.UUID,
) -> None:
    """Drive a booked delivery to ACCEPTED with this rider, in-process."""

    class _NoopDispatcher:
        def enqueue_dispatch(self, *a, **k) -> None: ...
        def schedule_timeout(self, *a, **k) -> None: ...

    async with sessionmaker() as session:
        service = build_dispatch_service(
            session, fake_redis, get_settings(), _NoopDispatcher()
        )
        await service.dispatch(delivery_id)
        await service.accept(delivery_id, rider_id)
        await session.commit()


async def test_public_tracking_returns_redacted_progress(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await _create(client, auth_headers)

    # No auth header — a tracking-link holder is not signed in.
    response = await client.get(f"/api/v1/track/{created['id']}/public")
    assert response.status_code == 200, response.text
    body = response.json()

    assert body["status"] == "pending"
    assert body["reference"].startswith("SOMA-")
    assert body["pickup_address"] == _BOOKING["pickup_address"]
    assert body["dropoff_address"] == _BOOKING["dropoff_address"]
    # The recipient's name is reduced to a first name + initial.
    assert body["recipient_name"] == "Ama M."
    # No rider yet, and the timeline already carries the first event.
    assert body["rider"] is None
    assert body["events"][0]["status"] == "pending"


async def test_public_tracking_withholds_private_fields(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await _create(client, auth_headers)
    body = (await client.get(f"/api/v1/track/{created['id']}/public")).json()

    # None of the private record leaks into the public view.
    for leaked in ("recipient_phone", "total_fare", "verification_code", "sender_id"):
        assert leaked not in body
    # And the recipient's real full name is not present anywhere in the payload.
    assert "Mensah" not in str(body)


async def test_public_tracking_reflects_status_advances(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await _create(client, auth_headers)
    did = created["id"]
    for status in ("accepted", "picked_up", "in_transit"):
        advanced = await client.post(
            f"/api/v1/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )
        assert advanced.status_code == 200, advanced.text

    body = (await client.get(f"/api/v1/track/{did}/public")).json()
    assert body["status"] == "in_transit"
    statuses = [event["status"] for event in body["events"]]
    assert statuses[-1] == "in_transit"


async def test_live_rider_position_is_exposed_while_the_trip_runs(
    client: AsyncClient, auth_headers: dict[str, str], fake_redis, sessionmaker
) -> None:
    """The browser map's dot: the assigned rider's current fix, on this trip only."""
    rider_id = await _rider_user_id(client, sessionmaker)
    store = RiderLocationStore(
        fake_redis, presence_ttl_s=get_settings().rider_presence_ttl_s
    )
    # Waiting by the pickup point, so dispatch can find them.
    await store.heartbeat(rider_id, _BOOKING["pickup_lat"], _BOOKING["pickup_lng"])

    created = await _create(client, auth_headers)
    did = uuid.UUID(created["id"])

    # Nobody assigned yet — no rider, and so no position.
    assert (await client.get(f"/api/v1/track/{did}/public")).json()["rider"] is None

    await _accept(fake_redis, sessionmaker, did, rider_id)
    # …and now under way, somewhere between the two ends.
    await store.heartbeat(rider_id, RIDER_LAT, RIDER_LNG)

    rider = (await client.get(f"/api/v1/track/{did}/public")).json()["rider"]
    assert rider is not None
    assert rider["lat"] == pytest.approx(RIDER_LAT, abs=1e-4)
    assert rider["lng"] == pytest.approx(RIDER_LNG, abs=1e-4)


async def test_rider_position_is_withheld_once_the_rider_goes_offline(
    client: AsyncClient, auth_headers: dict[str, str], fake_redis, sessionmaker
) -> None:
    """A lapsed heartbeat means no dot rather than a stale one — the map must not
    show a rider parked where they were ten minutes ago."""
    rider_id = await _rider_user_id(client, sessionmaker)
    store = RiderLocationStore(
        fake_redis, presence_ttl_s=get_settings().rider_presence_ttl_s
    )
    await store.heartbeat(rider_id, _BOOKING["pickup_lat"], _BOOKING["pickup_lng"])

    created = await _create(client, auth_headers)
    did = uuid.UUID(created["id"])
    await _accept(fake_redis, sessionmaker, did, rider_id)
    await store.go_offline(rider_id)

    rider = (await client.get(f"/api/v1/track/{did}/public")).json()["rider"]
    # The rider card still stands — only the position drops out.
    assert rider is not None
    assert rider["lat"] is None and rider["lng"] is None


async def test_public_tracking_is_readable_from_any_origin(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
    fake_redis,
    monkeypatch,
) -> None:
    """A partner plots this on their own site, so the browser must be allowed to
    read it cross-origin — CORS_ORIGINS lists our front-ends, not theirs.

    Run against an app configured the way production is, with a *restricted*
    origin list. That used to be the interesting part because the default was
    ``["*"]``, under which the CORS middleware answered for any origin anyway
    and this endpoint's own header proved nothing. The default is now narrow —
    the console goes through a same-origin proxy and needs no grant — so this
    reads the same either way, and pins the one route that genuinely must stay
    open to everyone.
    """
    created = await _create(client, auth_headers)

    from app.core.config import get_settings as _get_settings
    from app.core.database import get_session, get_session_factory
    from app.main import create_app
    from app.modules.riders.deps import get_redis_client

    monkeypatch.setenv("CORS_ORIGINS", "https://okadadrop.com")
    _get_settings.cache_clear()
    try:
        restricted = create_app()
    finally:
        _get_settings.cache_clear()

    async def _session():
        async with sessionmaker() as session:
            yield session

    restricted.dependency_overrides[get_session] = _session
    restricted.dependency_overrides[get_session_factory] = lambda: sessionmaker
    restricted.dependency_overrides[get_redis_client] = lambda: fake_redis

    transport = ASGITransport(app=restricted)
    async with AsyncClient(transport=transport, base_url="http://test") as foreign:
        response = await foreign.get(
            f"/api/v1/track/{created['id']}/public",
            headers={"Origin": "https://acme.example"},
        )

    assert response.status_code == 200, response.text
    assert response.headers["access-control-allow-origin"] == "*"


async def test_public_tracking_unknown_reference_is_404(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/track/00000000-0000-0000-0000-000000000000/public"
    )
    assert response.status_code == 404
