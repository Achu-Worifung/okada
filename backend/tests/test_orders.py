"""Integration tests for the marketplace order flow, end to end.

Covers customer checkout (pricing + payment), the seller's accept→ready
lifecycle, the spawned delivery that reuses the dispatch pipeline, and
cancellation/refund.
"""
from __future__ import annotations

from httpx import AsyncClient

from tests.test_sellers import add_item, open_store, register_seller


async def _seller_with_catalog(client: AsyncClient) -> tuple[dict, str]:
    """A ready-to-sell store. Returns (seller headers, item id)."""
    headers = await register_seller(client)
    await open_store(client, headers)
    item = await add_item(client, headers, name="Jollof", price=35.0)
    return headers, item["id"]


def _order_payload(store_id: str, item_id: str, *, qty: int = 2) -> dict:
    return {
        "store_id": store_id,
        "items": [{"item_id": item_id, "quantity": qty}],
        "dropoff_address": "East Legon — A&C Mall, Accra",
        "dropoff_lat": 5.6360,
        "dropoff_lng": -0.1530,
        "recipient_name": "Ama Mensah",
        "recipient_phone": "+233209876543",
        "payment_method": "cash",
    }


async def _store_id(client: AsyncClient, auth_headers: dict[str, str]) -> str:
    stores = await client.get("/api/v1/stores", headers=auth_headers)
    assert stores.status_code == 200, stores.text
    return stores.json()[0]["id"]


async def test_quote_sums_items_and_delivery(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)

    quote = await client.post(
        "/api/v1/orders/quote",
        json={
            "store_id": store_id,
            "items": [{"item_id": item_id, "quantity": 2}],
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
        },
        headers=auth_headers,
    )
    assert quote.status_code == 200, quote.text
    body = quote.json()
    assert body["item_subtotal"] == 70.0  # 2 × 35
    assert body["delivery_fare"] > 0
    assert body["total"] == round(body["item_subtotal"] + body["delivery_fare"], 2)


async def test_place_order_prices_and_records_payment(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order_payload(store_id, item_id),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["status"] == "placed"
    assert order["item_subtotal"] == 70.0
    assert order["total"] == round(order["item_subtotal"] + order["delivery_fare"], 2)
    assert len(order["items"]) == 1
    assert order["items"][0]["line_total"] == 70.0
    assert order["delivery_id"] is None


async def test_order_prices_are_server_side_not_client_trusted(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    # The schema has no price field, but a hostile client sending one must not
    # change what is charged — the subtotal is computed from the catalog.
    payload = {**_order_payload(store_id, item_id), "item_subtotal": 1, "total": 1}
    placed = await client.post("/api/v1/orders", json=payload, headers=auth_headers)
    assert placed.status_code == 201
    assert placed.json()["item_subtotal"] == 70.0


async def test_ready_spawns_a_delivery_and_customer_can_track_it(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    order = (
        await client.post(
            "/api/v1/orders",
            json=_order_payload(store_id, item_id),
            headers=auth_headers,
        )
    ).json()
    order_id = order["id"]

    # Seller works the queue: accept → prepare → ready.
    for action, expected in (
        ("accept", "accepted"),
        ("prepare", "preparing"),
    ):
        resp = await client.post(
            f"/api/v1/seller/orders/{order_id}/{action}", headers=seller
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == expected

    ready = await client.post(
        f"/api/v1/seller/orders/{order_id}/ready", headers=seller
    )
    assert ready.status_code == 200, ready.text
    delivery_id = ready.json()["delivery_id"]
    assert delivery_id is not None

    # The delivery is owned by the customer, so it shows in their delivery list
    # and is trackable via the existing courier flow.
    deliveries = await client.get("/api/v1/deliveries", headers=auth_headers)
    assert deliveries.status_code == 200
    ids = [d["id"] for d in deliveries.json()]
    assert delivery_id in ids

    # And the customer's order reflects that a delivery now carries it.
    got = await client.get(f"/api/v1/orders/{order_id}", headers=auth_headers)
    assert got.json()["delivery_id"] == delivery_id


async def test_seller_queue_lists_incoming_orders(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    await client.post(
        "/api/v1/orders",
        json=_order_payload(store_id, item_id),
        headers=auth_headers,
    )

    queue = await client.get("/api/v1/seller/orders", headers=seller)
    assert queue.status_code == 200, queue.text
    assert len(queue.json()) == 1
    assert queue.json()[0]["status"] == "placed"

    filtered = await client.get(
        "/api/v1/seller/orders?order_status=accepted", headers=seller
    )
    assert filtered.json() == []


async def test_customer_cancel_refunds_a_paid_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    # Pay with Paystack so the order settles to PAID in the fake provider.
    payload = {**_order_payload(store_id, item_id), "payment_method": "paystack"}
    order = (
        await client.post("/api/v1/orders", json=payload, headers=auth_headers)
    ).json()
    assert order["payment_status"] == "paid"

    cancelled = await client.post(
        f"/api/v1/orders/{order['id']}/cancel", headers=auth_headers
    )
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["payment_status"] == "refunded"


async def test_cannot_order_an_unavailable_item(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    await client.put(
        f"/api/v1/seller/items/{item_id}",
        json={"is_available": False},
        headers=seller,
    )
    placed = await client.post(
        "/api/v1/orders",
        json=_order_payload(store_id, item_id),
        headers=auth_headers,
    )
    assert placed.status_code == 422, placed.text


async def test_a_customer_cannot_read_another_customers_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    order = (
        await client.post(
            "/api/v1/orders",
            json=_order_payload(store_id, item_id),
            headers=auth_headers,
        )
    ).json()

    # A second customer (different phone) must not see it.
    await client.post("/api/v1/auth/otp/request", json={"phone": "+233240000000"})
    verify = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": "+233240000000", "code": "000000"},
    )
    other = {"Authorization": f"Bearer {verify.json()['access_token']}"}
    resp = await client.get(f"/api/v1/orders/{order['id']}", headers=other)
    assert resp.status_code == 404
