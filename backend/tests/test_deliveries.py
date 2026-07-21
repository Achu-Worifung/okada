"""Integration tests for the delivery booking and lifecycle flow."""
from __future__ import annotations

from httpx import AsyncClient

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


async def test_lifecycle_transitions(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    did = delivery["id"]
    for status in ("accepted", "picked_up", "in_transit", "delivered"):
        response = await client.post(
            f"/api/v1/deliveries/{did}/status", json={"status": status}, headers=auth_headers
        )
        assert response.status_code == 200, response.text
        assert response.json()["status"] == status
    assert response.json()["payment_status"] == "paid"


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


async def _create_and_deliver(client: AsyncClient, headers: dict[str, str]) -> str:
    delivery = await _create(client, headers)
    did = delivery["id"]
    for status in ("accepted", "picked_up", "in_transit", "delivered"):
        response = await client.post(
            f"/api/v1/deliveries/{did}/status", json={"status": status}, headers=headers
        )
        assert response.status_code == 200, response.text
    return did


async def test_rate_delivery_after_delivered(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    did = await _create_and_deliver(client, auth_headers)
    rated = await client.post(
        f"/api/v1/deliveries/{did}/rating",
        json={"rating": 5, "note": "Great service"},
        headers=auth_headers,
    )
    assert rated.status_code == 200, rated.text
    assert rated.json()["rating"] == 5
    assert rated.json()["rating_note"] == "Great service"


async def test_rate_delivery_before_delivered_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    response = await client.post(
        f"/api/v1/deliveries/{delivery['id']}/rating",
        json={"rating": 4},
        headers=auth_headers,
    )
    assert response.status_code == 409


async def test_rate_delivery_twice_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    did = await _create_and_deliver(client, auth_headers)
    first = await client.post(
        f"/api/v1/deliveries/{did}/rating", json={"rating": 5}, headers=auth_headers
    )
    assert first.status_code == 200
    second = await client.post(
        f"/api/v1/deliveries/{did}/rating", json={"rating": 3}, headers=auth_headers
    )
    assert second.status_code == 409


async def test_rate_delivery_out_of_range_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    delivery = await _create(client, auth_headers)
    response = await client.post(
        f"/api/v1/deliveries/{delivery['id']}/rating",
        json={"rating": 6},
        headers=auth_headers,
    )
    assert response.status_code == 422
