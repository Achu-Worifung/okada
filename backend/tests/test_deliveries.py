"""Integration tests for the delivery booking and lifecycle flow."""
from __future__ import annotations

from httpx import AsyncClient

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "payment_method": "paystack",
    "packages": [
        {
            "dropoff_address": "East Legon — A&C Mall, Accra",
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
            "package_size": "small",
            "package_description": "Documents and a phone charger",
            "recipient_name": "Ama Mensah",
            "recipient_phone": "+233209876543",
        }
    ],
}

_MULTI_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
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


async def _create(client: AsyncClient, headers: dict[str, str], booking: dict = _BOOKING) -> dict:
    response = await client.post("/api/v1/deliveries", json=booking, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


async def test_quote_endpoint(client: AsyncClient) -> None:
    response = await client.post("/api/v1/pricing/quote", json={"distance_km": 6.2})
    assert response.status_code == 200
    assert response.json()["total_fare"] > 0


async def test_quote_by_coords(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/pricing/quote/coords",
        json={
            "pickup_lat": 5.5560,
            "pickup_lng": -0.1820,
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["distance_km"] > 0
    assert body["total_fare"] > 0


async def test_create_delivery_prices_route(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    assert delivery["status"] == "pending"
    assert delivery["distance_km"] > 0
    assert delivery["total_fare"] > 0
    # Paystack fake settles instantly.
    assert delivery["payment_status"] == "paid"
    assert delivery["events"][0]["status"] == "pending"
    assert len(delivery["packages"]) == 1
    package = delivery["packages"][0]
    assert package["status"] == "pending"
    assert package["stops_away"] is None  # trip hasn't picked up yet
    assert package["tracking_code"].startswith("PKG-")


async def test_create_multi_package_delivery_sums_fare(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers, _MULTI_BOOKING)
    assert len(delivery["packages"]) == 2
    codes = {p["tracking_code"] for p in delivery["packages"]}
    assert len(codes) == 2  # each package gets its own code
    per_package_total = sum(p["fare"] for p in delivery["packages"])
    assert abs(per_package_total - delivery["total_fare"]) < 0.01
    assert [p["sequence"] for p in delivery["packages"]] == [0, 1]


async def test_list_and_get_delivery(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await _create(client, auth_headers)
    listed = await client.get("/api/v1/deliveries", headers=auth_headers)
    assert listed.status_code == 200
    assert any(d["id"] == created["id"] for d in listed.json())

    fetched = await client.get(f"/api/v1/deliveries/{created['id']}", headers=auth_headers)
    assert fetched.status_code == 200
    assert fetched.json()["id"] == created["id"]


async def test_lifecycle_transitions_via_debug_shim(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The unauthorized debug shim can still drive trip-level status (used by the
    tracking demo); per-package delivery goes through the rider-authorized
    endpoint exercised in test_dispatch.py."""
    delivery = await _create(client, auth_headers)
    did = delivery["id"]
    for status in ("accepted", "picked_up"):
        response = await client.post(
            f"/api/v1/deliveries/{did}/status", json={"status": status}, headers=auth_headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
    # picking up flips the package to in_transit, one stop away from delivery.
    picked_up = response.json()
    assert picked_up["packages"][0]["status"] == "in_transit"
    assert picked_up["packages"][0]["stops_away"] == 0

    # The trip only reaches DELIVERED once every package is delivered — the
    # generic shim cannot short-circuit that.
    rejected = await client.post(
        f"/api/v1/deliveries/{did}/status", json={"status": "delivered"}, headers=auth_headers
    )
    assert rejected.status_code == 409

    # The per-package debug shim lets the demo (no assigned rider) finish the
    # trip without hitting the rider-authorized endpoint.
    package_id = picked_up["packages"][0]["id"]
    delivered = await client.post(
        f"/api/v1/deliveries/{did}/packages/{package_id}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert delivered.status_code == 200, delivered.text
    assert delivered.json()["status"] == "delivered"
    assert delivered.json()["packages"][0]["status"] == "delivered"
    assert delivered.json()["payment_status"] == "paid"


async def test_package_status_shim_blocked_outside_debug(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    from app.core.config import Settings
    from app.core.config import get_settings as _get_settings
    from app.main import app

    created = await _create(client, auth_headers)
    package_id = created["packages"][0]["id"]

    app.dependency_overrides[_get_settings] = lambda: Settings(debug=False)
    try:
        blocked = await client.post(
            f"/api/v1/deliveries/{created['id']}/packages/{package_id}/status",
            json={"status": "delivered"},
            headers=auth_headers,
        )
    finally:
        app.dependency_overrides.pop(_get_settings, None)
    assert blocked.status_code == 403


async def test_cancel_delivery(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    response = await client.post(
        f"/api/v1/deliveries/{delivery['id']}/cancel", headers=auth_headers
    )
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "cancelled"


async def test_invalid_transition_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    response = await client.post(
        f"/api/v1/deliveries/{delivery['id']}/status",
        json={"status": "delivered"},
        headers=auth_headers,
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"
