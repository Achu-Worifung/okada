"""The seller dashboard's overview figures.

Mostly about what the numbers deliberately *exclude*: the delivery fare, which
is not the shop's money, and cancelled orders, which are not revenue but are
still orders.
"""
from __future__ import annotations

from httpx import AsyncClient

from tests.test_sellers import add_item, open_store, register_seller

_STATS = "/api/v1/seller/stats"


def _order(store_id: str, item_id: str, *, qty: int = 1) -> dict:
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


async def test_a_brand_new_store_reads_as_empty_not_broken(
    client: AsyncClient,
) -> None:
    headers = await register_seller(client)
    stats = await client.get(_STATS, headers=headers)
    assert stats.status_code == 200, stats.text
    body = stats.json()

    assert body["revenue"]["all_time"] == 0
    assert body["orders"]["total"] == 0
    assert body["top_items"] == []
    assert body["low_stock"] == []
    # No trade yet is not a fall in trade — there is nothing to compare against.
    assert body["revenue"]["change"] is None
    # The windows are always their full length, so a chart has an axis to draw.
    assert len(body["revenue_by_month"]) == 12
    assert len(body["orders_by_day"]) == 14


async def test_revenue_is_the_shops_takings_not_the_order_total(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The delivery fare belongs to the rider and the platform, not the shop."""
    seller = await register_seller(client)
    await open_store(client, seller)
    item = await add_item(client, seller, name="Jollof", price=35.0)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders", json=_order(store_id, item["id"], qty=2), headers=auth_headers
    )
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["delivery_fare"] > 0  # there is a fare to be excluded

    stats = (await client.get(_STATS, headers=seller)).json()
    assert stats["revenue"]["today"] == 70.0  # 2 × 35, no fare
    assert stats["revenue"]["all_time"] == 70.0
    assert stats["revenue"]["today"] != order["total"]


async def test_a_cancelled_order_counts_as_an_order_but_not_as_money(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)
    item = await add_item(client, seller, name="Jollof", price=35.0)
    store_id = await _store_id(client, auth_headers)

    keep = await client.post(
        "/api/v1/orders", json=_order(store_id, item["id"]), headers=auth_headers
    )
    drop = await client.post(
        "/api/v1/orders", json=_order(store_id, item["id"]), headers=auth_headers
    )
    assert keep.status_code == 201 and drop.status_code == 201
    cancelled = await client.post(
        f"/api/v1/orders/{drop.json()['id']}/cancel", headers=auth_headers
    )
    assert cancelled.status_code == 200, cancelled.text

    stats = (await client.get(_STATS, headers=seller)).json()
    assert stats["orders"]["total"] == 2
    assert stats["revenue"]["all_time"] == 35.0
    assert stats["status_breakdown"]["cancelled"] == 1
    # Still to be worked: the surviving order, not the cancelled one.
    assert stats["orders"]["active"] == 1


async def test_top_items_split_by_option(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """One dish in two portions is two rows, so a seller sees which one sells."""
    seller = await register_seller(client)
    await open_store(client, seller)
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Jollof",
            "price": 35.0,
            "variants": [
                {"sku": "REG", "option_values": {"Portion": "Regular"}, "price": 35.0},
                {"sku": "LRG", "option_values": {"Portion": "Large"}, "price": 50.0},
            ],
        },
        headers=seller,
    )
    assert created.status_code == 201, created.text
    item = created.json()
    large = next(v for v in item["variants"] if v["sku"] == "LRG")
    regular = next(v for v in item["variants"] if v["sku"] == "REG")
    store_id = await _store_id(client, auth_headers)

    for variant, qty in ((large, 3), (regular, 1)):
        payload = _order(store_id, item["id"])
        payload["items"][0]["variant_id"] = variant["id"]
        payload["items"][0]["quantity"] = qty
        placed = await client.post(
            "/api/v1/orders", json=payload, headers=auth_headers
        )
        assert placed.status_code == 201, placed.text

    top = (await client.get(_STATS, headers=seller)).json()["top_items"]
    assert [(row["name"], row["option"]) for row in top] == [
        ("Jollof", "Large"),
        ("Jollof", "Regular"),
    ]
    assert top[0]["quantity"] == 3
    assert top[0]["revenue"] == 150.0


async def test_low_stock_lists_what_is_running_out(client: AsyncClient) -> None:
    seller = await register_seller(client)
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Kente shirt",
            "price": 120.0,
            "low_stock_at": 3,
            "variants": [
                {"sku": "SIZ-S", "option_values": {"Size": "S"}, "price": 120.0, "stock": 2},
                {"sku": "SIZ-M", "option_values": {"Size": "M"}, "price": 120.0, "stock": 40},
                # Untracked: nothing to be low on.
                {"sku": "SIZ-L", "option_values": {"Size": "L"}, "price": 120.0},
            ],
        },
        headers=seller,
    )
    assert created.status_code == 201, created.text

    low = (await client.get(_STATS, headers=seller)).json()["low_stock"]
    assert [(row["name"], row["option"], row["stock"]) for row in low] == [
        ("Kente shirt", "S", 2)
    ]
    assert low[0]["threshold"] == 3


async def test_catalog_counts_items_variants_and_hidden(
    client: AsyncClient,
) -> None:
    seller = await register_seller(client)
    await add_item(client, seller, name="Jollof", price=35.0)
    hidden = await add_item(client, seller, name="Waakye", price=25.0)
    await client.put(
        f"/api/v1/seller/items/{hidden['id']}",
        json={"is_available": False},
        headers=seller,
    )
    await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Kente shirt",
            "price": 120.0,
            "variants": [
                {"sku": "S", "option_values": {"Size": "S"}, "price": 120.0},
                {"sku": "M", "option_values": {"Size": "M"}, "price": 120.0},
            ],
        },
        headers=seller,
    )

    catalog = (await client.get(_STATS, headers=seller)).json()["catalog"]
    assert catalog == {"items": 3, "hidden": 1, "variants": 2}


async def test_one_sellers_numbers_are_their_own(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    trading = await register_seller(client)
    await open_store(client, trading)
    item = await add_item(client, trading, name="Jollof", price=35.0)
    store_id = await _store_id(client, auth_headers)
    placed = await client.post(
        "/api/v1/orders", json=_order(store_id, item["id"]), headers=auth_headers
    )
    assert placed.status_code == 201, placed.text

    quiet = await register_seller(
        client, email="kofi@shop.gh", store_name="Kofi's Place"
    )
    stats = (await client.get(_STATS, headers=quiet)).json()
    assert stats["orders"]["total"] == 0
    assert stats["revenue"]["all_time"] == 0
