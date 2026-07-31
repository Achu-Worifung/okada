"""Tests for the public (unauthenticated) package-tracking endpoint.

The tracking-link view must show progress while withholding the private data on
the delivery record — no phone numbers, no fare, no handover code. These tests
pin both halves of that contract.
"""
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


async def test_public_tracking_unknown_reference_is_404(client: AsyncClient) -> None:
    response = await client.get(
        "/api/v1/track/00000000-0000-0000-0000-000000000000/public"
    )
    assert response.status_code == 404
