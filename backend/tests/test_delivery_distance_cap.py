"""The sender-side distance cap — a single delivery too far for one rider is
refused at booking (a route no one okada should take, e.g. inter-city)."""
from __future__ import annotations

from httpx import AsyncClient

# Accra pickup, Kumasi drop-off — ~200 km apart, far beyond the cap.
_TOO_FAR = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "dropoff_address": "Adum, Kumasi",
    "dropoff_lat": 6.6885,
    "dropoff_lng": -1.6244,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    "payment_method": "cash",
}

# A normal cross-Accra delivery, comfortably within the cap.
_WITHIN = {
    **_TOO_FAR,
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
}


async def test_booking_beyond_cap_is_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post("/api/v1/deliveries", json=_TOO_FAR, headers=auth_headers)
    assert resp.status_code == 422, resp.text
    error = resp.json()["error"]
    assert error["code"] == "validation_error"
    assert "too far" in error["message"].lower()
    assert error["details"]["distance_km"] > error["details"]["max_distance_km"]


async def test_booking_within_cap_succeeds(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post("/api/v1/deliveries", json=_WITHIN, headers=auth_headers)
    assert resp.status_code == 201, resp.text


async def test_order_endpoint_also_enforces_the_cap(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post("/api/v1/deliveries/order", json=_TOO_FAR, headers=auth_headers)
    assert resp.status_code == 422, resp.text
