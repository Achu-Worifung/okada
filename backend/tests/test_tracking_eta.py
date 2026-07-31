"""Per-recipient ETAs on the public tracking view.

The point of these: on a multi-drop trip the drops are visited in order, so each
recipient's estimate must be the cumulative drive time to *their* stop — an
earlier drop reads sooner than a later one. They must never all share one number.
"""
from __future__ import annotations

import uuid
from types import SimpleNamespace

from httpx import AsyncClient

from app.modules.enums import DeliveryStatus, StopStatus
from app.modules.tracking.service import PublicTrackingService
from app.providers.maps.fake import FakeGeoProvider

# Osu pickup, then three drops marching north-east — progressively farther along
# the route, so their cumulative ETAs must strictly increase.
_PICKUP = (5.5560, -0.1820)
_DROP_1 = (5.5900, -0.1700)
_DROP_2 = (5.6200, -0.1600)
_FINAL = (5.6360, -0.1530)


def _stop(seq: int, lat: float, lng: float, status=StopStatus.PENDING) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(), sequence=seq, dropoff_lat=lat, dropoff_lng=lng, status=status
    )


def _delivery(status: DeliveryStatus, stops, events=()) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        status=status,
        pickup_lat=_PICKUP[0],
        pickup_lng=_PICKUP[1],
        dropoff_lat=_FINAL[0],
        dropoff_lng=_FINAL[1],
        stops=list(stops),
        events=list(events),
    )


async def test_multi_drop_etas_strictly_increase() -> None:
    service = PublicTrackingService(repository=None, geo=FakeGeoProvider())
    stops = [_stop(0, *_DROP_1), _stop(1, *_DROP_2)]
    delivery = _delivery(DeliveryStatus.IN_TRANSIT, stops)

    etas = await service._etas(delivery)

    first = etas[f"stop:{stops[0].id}"]
    second = etas[f"stop:{stops[1].id}"]
    final = etas["final"]
    # Each drop farther along the route arrives later — never the same estimate.
    assert first < second < final
    assert first >= 1


async def test_delivered_stop_is_skipped_and_others_shift_earlier() -> None:
    service = PublicTrackingService(repository=None, geo=FakeGeoProvider())
    done = _stop(0, *_DROP_1, status=StopStatus.DELIVERED)
    pending = _stop(1, *_DROP_2)
    delivery = _delivery(DeliveryStatus.IN_TRANSIT, [done, pending])

    etas = await service._etas(delivery)

    # The completed drop carries no ETA; the remaining route is measured from the
    # rider forward, so the next drop comes before the final one.
    assert f"stop:{done.id}" not in etas
    assert etas[f"stop:{pending.id}"] < etas["final"]


async def test_no_eta_before_a_rider_or_after_delivery() -> None:
    service = PublicTrackingService(repository=None, geo=FakeGeoProvider())
    assert await service._etas(_delivery(DeliveryStatus.PENDING, [])) == {}
    assert await service._etas(_delivery(DeliveryStatus.DELIVERED, [])) == {}
    assert await service._etas(_delivery(DeliveryStatus.CANCELLED, [])) == {}


async def test_public_endpoint_exposes_eta_when_live(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    booking = {
        "pickup_address": "Osu — Oxford Street, Accra",
        "pickup_lat": _PICKUP[0], "pickup_lng": _PICKUP[1],
        "dropoff_address": "East Legon — A&C Mall, Accra",
        "dropoff_lat": _FINAL[0], "dropoff_lng": _FINAL[1],
        "package_size": "small",
        "recipient_name": "Ama Mensah",
        "recipient_phone": "+233209876543",
        "payment_method": "paystack",
    }
    created = (await client.post("/api/v1/deliveries", json=booking, headers=auth_headers)).json()
    did = created["id"]

    # No ETA while still finding a rider.
    pending = (await client.get(f"/api/v1/track/{did}/public")).json()
    assert pending["eta_min"] is None

    for status in ("accepted", "picked_up", "in_transit"):
        await client.post(
            f"/api/v1/deliveries/{did}/status", json={"status": status}, headers=auth_headers
        )

    live = (await client.get(f"/api/v1/track/{did}/public")).json()
    assert isinstance(live["eta_min"], int) and live["eta_min"] >= 1
