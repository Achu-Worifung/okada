"""Cross-store item search + feed, category filtering, and near-me store sort."""
from __future__ import annotations

from httpx import AsyncClient

from tests.test_sellers import add_item, register_seller


async def _open_store_at(
    client: AsyncClient, *, email: str, name: str, lat: float, lng: float
) -> dict[str, str]:
    seller = await register_seller(client, email=email, store_name=name)
    resp = await client.put(
        "/api/v1/seller/store",
        json={"address": name, "lat": lat, "lng": lng, "is_open": True},
        headers=seller,
    )
    assert resp.status_code == 200, resp.text
    return seller


async def test_search_finds_items_across_stores(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    kitchen = await _open_store_at(
        client, email="a@a.gh", name="Kitchen", lat=5.55, lng=-0.18
    )
    pharmacy = await _open_store_at(
        client, email="b@b.gh", name="Pharmacy", lat=5.60, lng=-0.20
    )
    await add_item(client, kitchen, name="Jollof Rice", price=35.0)
    await add_item(client, pharmacy, name="Rice cakes", price=10.0)
    await add_item(client, pharmacy, name="Paracetamol", price=5.0)

    hits = await client.get("/api/v1/discovery/search?q=rice", headers=auth_headers)
    assert hits.status_code == 200, hits.text
    names = sorted(h["name"] for h in hits.json())
    assert names == ["Jollof Rice", "Rice cakes"]
    # Results carry their store's identity for the cross-store list.
    assert all("store_name" in h and "store_id" in h for h in hits.json())


async def test_search_respects_category(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller = await _open_store_at(
        client, email="c@c.gh", name="Corner", lat=5.55, lng=-0.18
    )
    await client.post(
        "/api/v1/seller/items",
        json={"name": "Cough syrup", "price": 8.0, "category": "pharmacy"},
        headers=seller,
    )
    await client.post(
        "/api/v1/seller/items",
        json={"name": "Cough drops snack", "price": 3.0, "category": "grocery"},
        headers=seller,
    )
    hits = await client.get(
        "/api/v1/discovery/search?q=cough&category=pharmacy", headers=auth_headers
    )
    assert [h["name"] for h in hits.json()] == ["Cough syrup"]


async def test_feed_lists_available_items(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller = await _open_store_at(
        client, email="d@d.gh", name="Deli", lat=5.55, lng=-0.18
    )
    await add_item(client, seller, name="Banku", price=15.0)
    feed = await client.get("/api/v1/discovery/feed", headers=auth_headers)
    assert feed.status_code == 200
    assert any(i["name"] == "Banku" for i in feed.json())


async def test_stores_sorted_near_me(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await _open_store_at(client, email="far@x.gh", name="Far", lat=6.20, lng=-0.90)
    await _open_store_at(client, email="near@x.gh", name="Near", lat=5.56, lng=-0.19)

    # Query from a point next to "Near".
    ordered = await client.get(
        "/api/v1/stores?lat=5.56&lng=-0.19", headers=auth_headers
    )
    assert ordered.status_code == 200, ordered.text
    names = [s["name"] for s in ordered.json()]
    assert names[0] == "Near"


async def test_search_quotes_the_cheapest_option_not_the_fallback_price(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A search result for an item with variants must not quote ``price``.

    ``StoreItem.price`` is the fallback a seller types before pricing the
    matrix — for jollof sold in three portions nobody pays it, and quoting it
    would make search and the store page disagree about what the item costs.
    """
    kitchen = await _open_store_at(
        client, email="c@c.gh", name="Kitchen", lat=5.55, lng=-0.18
    )
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Jollof rice",
            "price": 999.0,  # deliberately absurd: nothing should ever show it
            "attribute_selection": [
                {
                    "name": "Portion",
                    "type": "select",
                    "selected": ["Regular", "Large"],
                }
            ],
            "variants": [
                {
                    "sku": "POR-REGULAR",
                    "option_values": {"Portion": "Regular"},
                    "price": 35.0,
                },
                {
                    "sku": "POR-LARGE",
                    "option_values": {"Portion": "Large"},
                    "price": 50.0,
                },
            ],
        },
        headers=kitchen,
    )
    assert created.status_code == 201, created.text

    hits = await client.get(
        "/api/v1/discovery/search?q=jollof", headers=auth_headers
    )
    assert hits.status_code == 200, hits.text
    hit = next(h for h in hits.json() if h["name"] == "Jollof rice")
    assert hit["price"] == 35.0
    assert hit["price_varies"] is True


async def test_search_price_of_a_flat_item_is_its_own(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    kitchen = await _open_store_at(
        client, email="d@d.gh", name="Kitchen", lat=5.55, lng=-0.18
    )
    await add_item(client, kitchen, name="Waakye", price=25.0)

    hits = await client.get(
        "/api/v1/discovery/search?q=waakye", headers=auth_headers
    )
    hit = next(h for h in hits.json() if h["name"] == "Waakye")
    assert hit["price"] == 25.0
    # No options, so no range — the client must not hedge with "from".
    assert hit["price_varies"] is False


async def test_search_price_ignores_a_variant_the_seller_switched_off(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A hidden variant must not widen the advertised range.

    Cheapest-of would otherwise happily quote a price nobody can buy, which is
    the same bait the fallback price was.
    """
    kitchen = await _open_store_at(
        client, email="e@e.gh", name="Kitchen", lat=5.55, lng=-0.18
    )
    created = await client.post(
        "/api/v1/seller/items",
        json={
            "name": "Kelewele",
            "price": 15.0,
            "variants": [
                {
                    "sku": "SMALL",
                    "option_values": {"Portion": "Small"},
                    "price": 5.0,
                    "is_active": False,
                },
                {
                    "sku": "BIG",
                    "option_values": {"Portion": "Big"},
                    "price": 20.0,
                },
            ],
        },
        headers=kitchen,
    )
    assert created.status_code == 201, created.text

    hits = await client.get(
        "/api/v1/discovery/search?q=kelewele", headers=auth_headers
    )
    hit = next(h for h in hits.json() if h["name"] == "Kelewele")
    assert hit["price"] == 20.0, "the 5.00 variant is off and cannot be bought"
    assert hit["price_varies"] is False, "one live variant is not a range"
