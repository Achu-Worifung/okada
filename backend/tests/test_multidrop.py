"""Tests for multi-stop deliveries (one pickup, several drop-offs, one rider)."""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.riders.location_store import RiderLocationStore

PICKUP_LAT, PICKUP_LNG = 5.5560, -0.1820  # Osu

_FINAL_DROP = {
    "dropoff_address": "East Legon Hills, Accra",
    "dropoff_lat": 5.6900,
    "dropoff_lng": -0.1100,
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "package_size": "small",
}

_WAYPOINTS = [
    {
        "dropoff_address": "Spintex Road, Accra",
        "dropoff_lat": 5.6260,
        "dropoff_lng": -0.1090,
        "recipient_name": "Kofi Boateng",
        "recipient_phone": "+233201112222",
        "package_size": "medium",
    },
    {
        "dropoff_address": "American House, East Legon, Accra",
        "dropoff_lat": 5.6440,
        "dropoff_lng": -0.1490,
        "recipient_name": "Efua Owusu",
        "recipient_phone": "+233203334444",
        "package_size": "small",
    },
]


def _booking(*, stops: list[dict] | None = None) -> dict:
    return {
        "pickup_address": "Osu — Oxford Street, Accra",
        "pickup_lat": PICKUP_LAT,
        "pickup_lng": PICKUP_LNG,
        **_FINAL_DROP,
        "package_description": None,
        "payment_method": "paystack",
        "additional_stops": stops or [],
    }


class _NoopDispatcher:
    def enqueue_dispatch(self, *a, **k) -> None: ...
    def schedule_timeout(self, *a, **k) -> None: ...


async def _assign_self_as_rider(
    client: AsyncClient,
    headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
    booking: dict,
) -> tuple[uuid.UUID, dict]:
    created = (await client.post("/api/v1/deliveries", json=booking, headers=headers)).json()
    did = uuid.UUID(created["id"])
    rider = uuid.UUID(created["sender_id"])
    settings = get_settings()
    await RiderLocationStore(
        fake_redis, presence_ttl_s=settings.rider_presence_ttl_s
    ).heartbeat(rider, PICKUP_LAT, PICKUP_LNG)
    async with sessionmaker() as session:
        svc = build_dispatch_service(session, fake_redis, settings, _NoopDispatcher())
        await svc.dispatch(did)
        await svc.accept(did, rider)
        await session.commit()
    return did, created


async def test_single_drop_unchanged(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.post("/api/v1/deliveries", json=_booking(), headers=auth_headers)
    assert res.status_code == 201, res.text
    assert res.json()["stops"] == []


async def test_multidrop_persists_stops_and_costs_more(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    single = (
        await client.post("/api/v1/deliveries", json=_booking(), headers=auth_headers)
    ).json()
    multi = (
        await client.post(
            "/api/v1/deliveries", json=_booking(stops=_WAYPOINTS), headers=auth_headers
        )
    ).json()

    # The two waypoints are persisted in visiting order…
    assert [s["sequence"] for s in multi["stops"]] == [0, 1]
    assert multi["stops"][0]["recipient_name"] == "Kofi Boateng"
    assert all(s["status"] == "pending" for s in multi["stops"])
    # …and the detour is priced (pickup → wp → wp → final is longer than direct).
    assert multi["total_fare"] > single["total_fare"]
    assert multi["distance_km"] > single["distance_km"]


async def test_multidrop_completion_flow(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    did, created = await _assign_self_as_rider(
        client, auth_headers, fake_redis, sessionmaker, _booking(stops=_WAYPOINTS)
    )
    stop_ids = [s["id"] for s in created["stops"]]

    for status in ("picked_up", "in_transit"):
        r = await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )
        assert r.status_code == 200, r.text

    # Can't finish while waypoints are still pending.
    blocked = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert blocked.status_code == 409

    # Deliver each waypoint…
    for i, stop_id in enumerate(stop_ids):
        done = await client.post(
            f"/api/v1/riders/deliveries/{did}/stops/{stop_id}/delivered",
            headers=auth_headers,
        )
        assert done.status_code == 200, done.text
        stops = done.json()["stops"]
        remaining = [s for s in stops if s["status"] != "delivered"]
        assert len(remaining) == len(stop_ids) - (i + 1)
        # Whatever is still outstanding, exactly one of them is the leg being
        # ridden now — that's what tells a sender their own item is on its way.
        assert len([s for s in stops if s["status"] == "in_transit"]) == len(
            remaining[:1]
        )

    # …then the final destination completes the delivery.
    finished = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert finished.status_code == 200, finished.text
    assert finished.json()["status"] == "delivered"


async def test_pickup_marks_only_the_first_stop_in_transit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Picking the packages up puts the first drop — and only it — on its way."""
    did, created = await _assign_self_as_rider(
        client, auth_headers, fake_redis, sessionmaker, _booking(stops=_WAYPOINTS)
    )
    assert all(s["status"] == "pending" for s in created["stops"])

    picked = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "picked_up"},
        headers=auth_headers,
    )
    assert picked.status_code == 200, picked.text
    stops = sorted(picked.json()["stops"], key=lambda s: s["sequence"])
    assert [s["status"] for s in stops] == ["in_transit", "pending"]


async def test_delivering_a_stop_advances_the_next_one(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The active leg moves along the route without the rider declaring it."""
    did, created = await _assign_self_as_rider(
        client, auth_headers, fake_redis, sessionmaker, _booking(stops=_WAYPOINTS)
    )
    first, second = (s["id"] for s in sorted(created["stops"], key=lambda s: s["sequence"]))
    for status in ("picked_up", "in_transit"):
        await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )

    done = await client.post(
        f"/api/v1/riders/deliveries/{did}/stops/{first}/delivered",
        headers=auth_headers,
    )
    assert done.status_code == 200, done.text
    by_id = {s["id"]: s["status"] for s in done.json()["stops"]}
    assert by_id[first] == "delivered"
    assert by_id[second] == "in_transit"


async def test_cannot_finish_while_a_stop_is_still_in_transit(
    client: AsyncClient,
    auth_headers: dict[str, str],
    fake_redis,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """An IN_TRANSIT stop is outstanding. A PENDING-only guard would have let the
    rider close the trip with the leg they're riding still undelivered."""
    did, _ = await _assign_self_as_rider(
        client, auth_headers, fake_redis, sessionmaker, _booking(stops=_WAYPOINTS)
    )
    for status in ("picked_up", "in_transit"):
        await client.post(
            f"/api/v1/riders/deliveries/{did}/status",
            json={"status": status},
            headers=auth_headers,
        )

    blocked = await client.post(
        f"/api/v1/riders/deliveries/{did}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert blocked.status_code == 409


async def test_non_rider_cannot_complete_stop(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    created = (
        await client.post(
            "/api/v1/deliveries", json=_booking(stops=_WAYPOINTS), headers=auth_headers
        )
    ).json()
    # rider_id is null (not assigned), so the caller isn't the rider → 403.
    res = await client.post(
        f"/api/v1/riders/deliveries/{created['id']}/stops/{created['stops'][0]['id']}/delivered",
        headers=auth_headers,
    )
    assert res.status_code == 403
