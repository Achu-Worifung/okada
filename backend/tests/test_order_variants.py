"""Checkout for items that come in more than one option.

The catalog side of variants is covered in ``test_catalog_variants``; this is
what happens when a customer buys one — which price is charged, what the order
remembers it was, and what the stock count does on the way in and back out.
"""
from __future__ import annotations

from httpx import AsyncClient

from tests.test_sellers import open_store, register_seller


async def _store_with_variants(client: AsyncClient) -> tuple[dict, dict]:
    """An open store selling jollof in two portions. Returns (headers, item)."""
    headers = await register_seller(client)
    await open_store(client, headers)
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Jollof",
            "price": 35.0,
            "low_stock_at": 3,
            "attribute_selection": [
                {
                    "name": "Portion",
                    "type": "select",
                    "selected": ["Regular", "Large"],
                }
            ],
            "variants": [
                {
                    "sku": "REG",
                    "option_values": {"Portion": "Regular"},
                    "price": 35.0,
                    "stock": 10,
                },
                {
                    "sku": "LRG",
                    "option_values": {"Portion": "Large"},
                    "price": 50.0,
                    "stock": 2,
                },
            ],
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    return headers, created.json()


def _order(store_id: str, item_id: str, variant_id: str | None, qty: int) -> dict:
    line = {"item_id": item_id, "quantity": qty}
    if variant_id is not None:
        line["variant_id"] = variant_id
    return {
        "store_id": store_id,
        "items": [line],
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


def _variant(item: dict, sku: str) -> dict:
    return next(v for v in item["variants"] if v["sku"] == sku)


async def test_the_variants_price_is_charged_not_the_items(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")

    quote = await client.post(
        "/api/v1/orders/quote",
        json={
            "store_id": store_id,
            "items": [
                {"item_id": item["id"], "variant_id": large["id"], "quantity": 2}
            ],
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
        },
        headers=auth_headers,
    )
    assert quote.status_code == 200, quote.text
    # 2 × 50 (the large), not 2 × 35 (the item's own price).
    assert quote.json()["item_subtotal"] == 100.0


async def test_the_order_remembers_which_option_was_bought(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], large["id"], 1),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    line = placed.json()["items"][0]
    assert line["variant_id"] == large["id"]
    # The snapshot, not just the id: renaming the value later must not change
    # what this order says it was.
    assert line["option_values"] == {"Portion": "Large"}
    assert line["unit_price"] == 50.0


async def test_placing_an_order_takes_the_stock_off_the_shelf(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    regular = _variant(item, "REG")

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], regular["id"], 3),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text

    catalog = await client.get("/api/v1/seller/items", headers=seller)
    after = _variant(catalog.json()[0], "REG")
    assert after["stock"] == 7  # 10 − 3


async def test_cancelling_puts_the_stock_back(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    regular = _variant(item, "REG")

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], regular["id"], 4),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    cancelled = await client.post(
        f"/api/v1/orders/{placed.json()['id']}/cancel", headers=auth_headers
    )
    assert cancelled.status_code == 200, cancelled.text

    catalog = await client.get("/api/v1/seller/items", headers=seller)
    assert _variant(catalog.json()[0], "REG")["stock"] == 10


async def test_ordering_more_than_is_left_is_refused(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")  # 2 in stock

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], large["id"], 3),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    # Says the number: "out of stock" when two are left sends a buyer away.
    assert "Only 2 left" in denied.text


async def test_an_item_with_options_cannot_be_ordered_without_choosing(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    _, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], None, 1),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    assert "Choose an option" in denied.text


async def test_a_flat_item_refuses_a_variant_it_does_not_have(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")

    flat = await client.post(
        "/api/v1/seller/items",
        json={"name": "Bottled water", "price": 5.0},
        headers=seller,
    )
    assert flat.status_code == 201, flat.text

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, flat.json()["id"], large["id"], 1),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    assert "doesn't come in options" in denied.text


async def test_a_retired_variant_cannot_be_ordered(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")

    retired = await client.put(
        f"/api/v1/seller/items/{item['id']}",
        json={
            "variants": [
                {
                    "sku": "REG",
                    "option_values": {"Portion": "Regular"},
                    "price": 35.0,
                    "stock": 10,
                },
                {
                    "sku": "LRG",
                    "option_values": {"Portion": "Large"},
                    "price": 50.0,
                    "stock": 2,
                    "is_active": False,
                },
            ]
        },
        headers=seller,
    )
    assert retired.status_code == 200, retired.text

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], large["id"], 1),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    assert "no longer available" in denied.text


async def test_untracked_stock_never_blocks_an_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A seller who doesn't count stock must not hit a stock wall."""
    seller = await register_seller(client)
    await open_store(client, seller)
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Waakye",
            "price": 25.0,
            "variants": [
                {"sku": "REG", "option_values": {"Portion": "Regular"}, "price": 25.0}
            ],
        },
        headers=seller,
    )
    assert created.status_code == 201, created.text
    item = created.json()
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], item["variants"][0]["id"], 99),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    catalog = await client.get("/api/v1/seller/items", headers=seller)
    assert catalog.json()[0]["variants"][0]["stock"] is None


async def test_the_customer_catalog_carries_what_a_chooser_needs(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The store-detail payload is the customer app's whole source of truth.

    It has to answer "what can I choose, what does each one cost, and is it
    there" in one request — the phone this app is written for should not be
    made to fetch a second document to render a menu. This pins that contract:
    the mobile chooser reads exactly these fields, and a rename here is a
    silently broken sheet there.
    """
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)

    detail = await client.get(f"/api/v1/stores/{store_id}", headers=auth_headers)
    assert detail.status_code == 200, detail.text
    jollof = next(i for i in detail.json()["items"] if i["name"] == "Jollof")

    # The axes to offer, in the seller's order.
    assert jollof["attribute_selection"] == [
        {
            "attribute_id": None,
            "name": "Portion",
            "type": "select",
            "selected": ["Regular", "Large"],
        }
    ]

    large = _variant(jollof, "LRG")
    assert large["option_values"] == {"Portion": "Large"}
    assert large["price"] == 50.0
    assert large["is_active"] is True
    assert large["in_stock"] is True
    # `stock` is what the app caps its stepper on; `in_stock` is what greys a
    # value out. Both, because null stock means "not counted", not "none left".
    assert large["stock"] == 2


async def test_a_sold_out_option_is_still_listed_and_says_so(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """Out of stock is not the same as gone.

    The customer app strikes the value through rather than hiding it: an option
    that silently disappears reads as "this shop doesn't do large" instead of
    "they're out today", and the seller loses the sale twice.
    """
    seller, item = await _store_with_variants(client)
    store_id = await _store_id(client, auth_headers)
    large = _variant(item, "LRG")

    # Buy the last two.
    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], large["id"], 2),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text

    detail = await client.get(f"/api/v1/stores/{store_id}", headers=auth_headers)
    jollof = next(i for i in detail.json()["items"] if i["name"] == "Jollof")
    sold_out = _variant(jollof, "LRG")

    assert sold_out["stock"] == 0
    assert sold_out["in_stock"] is False
    assert sold_out["is_active"] is True, "still listed, just empty"
    # Regular is untouched, so the item itself is still orderable.
    assert _variant(jollof, "REG")["in_stock"] is True


# --- flat items that count their stock -------------------------------------


async def _counted_flat_item(client: AsyncClient, stock: int = 3) -> tuple[dict, dict]:
    """An open store selling one counted thing with no options at all."""
    headers = await register_seller(client)
    await open_store(client, headers)
    created = await client.post(
        "/api/v1/seller/items",
        json={"name": "Rice cooker", "price": 400.0, "stock": stock, "low_stock_at": 2},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    return headers, created.json()


async def test_a_counted_flat_item_is_ordered_without_choosing_anything(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The counter resolves implicitly.

    A cart line that names only the item is what every client sends for a flat
    item — including one built before the seller started counting — and it has
    to keep working, and keep decrementing.
    """
    seller, item = await _counted_flat_item(client)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], None, 2),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    line = placed.json()["items"][0]
    assert line["unit_price"] == 400.0
    assert line["option_values"] == {}

    catalog = await client.get("/api/v1/seller/items", headers=seller)
    assert catalog.json()[0]["total_stock"] == 1  # 3 − 2


async def test_naming_the_counter_explicitly_works_too(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The mobile cart carries the variant so its stepper can cap on the count."""
    seller, item = await _counted_flat_item(client)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], item["variants"][0]["id"], 1),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    catalog = await client.get("/api/v1/seller/items", headers=seller)
    assert catalog.json()[0]["total_stock"] == 2


async def test_a_counted_flat_item_refuses_a_variant_from_elsewhere(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _counted_flat_item(client)
    store_id = await _store_id(client, auth_headers)
    other = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Jollof",
            "price": 35.0,
            "variants": [
                {"sku": "LRG", "option_values": {"Portion": "Large"}, "price": 50.0}
            ],
        },
        headers=seller,
    )
    assert other.status_code == 201, other.text

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], other.json()["variants"][0]["id"], 1),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    assert "doesn't come in options" in denied.text


async def test_running_out_of_a_flat_item_says_so_without_a_dangling_option(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The counter has no label, so the item's own name is the whole name."""
    _, item = await _counted_flat_item(client, stock=1)
    store_id = await _store_id(client, auth_headers)

    denied = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], None, 2),
        headers=auth_headers,
    )
    assert denied.status_code == 422, denied.text
    assert "Only 1 left of “Rice cooker”" in denied.text
    assert "Rice cooker · " not in denied.text


async def test_cancelling_puts_a_flat_items_stock_back(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, item = await _counted_flat_item(client)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], None, 3),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text
    cancelled = await client.post(
        f"/api/v1/orders/{placed.json()['id']}/cancel", headers=auth_headers
    )
    assert cancelled.status_code == 200, cancelled.text

    catalog = await client.get("/api/v1/seller/items", headers=seller)
    assert catalog.json()[0]["total_stock"] == 3


async def test_a_sold_out_flat_item_reads_as_sold_out_to_a_customer(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """What greys the row out in the app: no options, and nothing left."""
    _, item = await _counted_flat_item(client, stock=1)
    store_id = await _store_id(client, auth_headers)

    placed = await client.post(
        "/api/v1/orders",
        json=_order(store_id, item["id"], None, 1),
        headers=auth_headers,
    )
    assert placed.status_code == 201, placed.text

    detail = await client.get(f"/api/v1/stores/{store_id}", headers=auth_headers)
    cooker = next(i for i in detail.json()["items"] if i["name"] == "Rice cooker")
    assert cooker["has_options"] is False
    assert cooker["total_stock"] == 0
    assert cooker["variants"][0]["in_stock"] is False
