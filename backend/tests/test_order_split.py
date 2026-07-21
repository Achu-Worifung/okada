"""Tests for direction-aware splitting of a multi-drop order across riders."""
from __future__ import annotations

from httpx import AsyncClient

from app.modules.deliveries.routing import Drop, cluster_drops
from app.modules.enums import PackageSize

PICKUP_LAT, PICKUP_LNG = 5.5900, -0.1900


def _drop(lat: float, lng: float, name: str = "R") -> Drop:
    return Drop(
        address=name,
        lat=lat,
        lng=lng,
        recipient_name=name,
        recipient_phone="+233200000000",
        package_size=PackageSize.SMALL,
    )


# ----- clustering unit tests -------------------------------------------------


def test_same_direction_stays_one_cluster() -> None:
    drops = [_drop(5.70, -0.18), _drop(5.68, -0.175), _drop(5.66, -0.185)]  # all ~north
    clusters = cluster_drops(PICKUP_LAT, PICKUP_LNG, drops)
    assert len(clusters) == 1


def test_north_and_south_split_into_two() -> None:
    drops = [_drop(5.70, -0.19, "north"), _drop(5.48, -0.19, "south")]
    clusters = cluster_drops(PICKUP_LAT, PICKUP_LNG, drops)
    assert len(clusters) == 2


def test_single_drop_is_one_cluster() -> None:
    assert len(cluster_drops(PICKUP_LAT, PICKUP_LNG, [_drop(5.70, -0.18)])) == 1


# ----- endpoint integration --------------------------------------------------

_PICKUP = {
    "pickup_address": "Central, Accra",
    "pickup_lat": PICKUP_LAT,
    "pickup_lng": PICKUP_LNG,
    "package_description": None,
    "payment_method": "paystack",
}
_NORTH = {
    "dropoff_address": "North, Accra",
    "dropoff_lat": 5.7000,
    "dropoff_lng": -0.1800,
    "recipient_name": "Ama North",
    "recipient_phone": "+233201111111",
    "package_size": "small",
}
_SOUTH = {
    "dropoff_address": "South, Accra",
    "dropoff_lat": 5.4800,
    "dropoff_lng": -0.2000,
    "recipient_name": "Kofi South",
    "recipient_phone": "+233202222222",
    "package_size": "small",
}
_NORTH_2 = {
    "dropoff_address": "Also north, Accra",
    "dropoff_lat": 5.6800,
    "dropoff_lng": -0.1750,
    "recipient_name": "Efua North",
    "recipient_phone": "+233203333333",
    "package_size": "small",
}


async def test_order_same_direction_one_rider(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    body = {**_PICKUP, **_NORTH, "additional_stops": [_NORTH_2]}
    res = await client.post("/api/v1/deliveries/order", json=body, headers=auth_headers)
    assert res.status_code == 201, res.text
    order = res.json()
    assert order["split"] is False
    assert len(order["deliveries"]) == 1
    assert order["order_group_id"] is None
    # Both drops ride together (final + one waypoint).
    assert len(order["deliveries"][0]["stops"]) == 1


async def test_order_divergent_splits_across_riders(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    body = {**_PICKUP, **_NORTH, "additional_stops": [_SOUTH]}
    res = await client.post("/api/v1/deliveries/order", json=body, headers=auth_headers)
    assert res.status_code == 201, res.text
    order = res.json()
    assert order["split"] is True
    assert len(order["deliveries"]) == 2
    # Both siblings share one order id and each is its own single-drop delivery.
    gid = order["order_group_id"]
    assert gid is not None
    assert all(d["order_group_id"] == gid for d in order["deliveries"])
    assert all(d["stops"] == [] for d in order["deliveries"])
    assert all(d["status"] == "pending" for d in order["deliveries"])


async def test_order_single_drop_not_split(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    body = {**_PICKUP, **_NORTH, "additional_stops": []}
    res = await client.post("/api/v1/deliveries/order", json=body, headers=auth_headers)
    assert res.status_code == 201, res.text
    order = res.json()
    assert order["split"] is False
    assert len(order["deliveries"]) == 1
