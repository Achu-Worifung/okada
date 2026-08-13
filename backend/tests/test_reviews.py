"""Store reviews (eligibility, aggregates, moderation) and heuristic recs."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.test_orders import _order_payload, _seller_with_catalog, _store_id

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _deliver_an_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> tuple[str, str]:
    """Place an order and drive it to DELIVERED. Returns (store_id, order_id)."""
    seller, item_id = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    order = (
        await client.post(
            "/api/v1/orders", json=_order_payload(store_id, item_id), headers=auth_headers
        )
    ).json()
    order_id = order["id"]
    for action in ("accept", "prepare", "ready"):
        resp = await client.post(
            f"/api/v1/seller/orders/{order_id}/{action}", headers=seller
        )
        assert resp.status_code == 200, resp.text
    delivery_id = resp.json()["delivery_id"]

    # Drive the spawned delivery to delivered via the debug status endpoint.
    for status in ("accepted", "picked_up", "in_transit", "delivered"):
        r = await client.post(
            f"/api/v1/deliveries/{delivery_id}/status",
            json={"status": status},
            headers=auth_headers,
        )
        assert r.status_code == 200, r.text
    return store_id, order_id


async def test_review_requires_a_delivered_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller, _ = await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)
    # No delivered order yet → 403.
    resp = await client.post(
        f"/api/v1/stores/{store_id}/reviews",
        json={"rating": 5, "comment": "Great"},
        headers=auth_headers,
    )
    assert resp.status_code == 403, resp.text


async def test_eligibility_is_false_without_a_delivered_order(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """The same rule the POST enforces, asked before the action is offered."""
    await _seller_with_catalog(client)
    store_id = await _store_id(client, auth_headers)

    resp = await client.get(
        f"/api/v1/stores/{store_id}/reviews/eligibility", headers=auth_headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"can_review": False, "reason": "no_delivered_order"}

    # And the POST agrees — a client that trusts the flag is never surprised.
    posted = await client.post(
        f"/api/v1/stores/{store_id}/reviews", json={"rating": 5}, headers=auth_headers
    )
    assert posted.status_code == 403, posted.text


async def test_eligibility_is_spent_once_the_review_is_written(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    store_id, _ = await _deliver_an_order(client, auth_headers)

    earned = await client.get(
        f"/api/v1/stores/{store_id}/reviews/eligibility", headers=auth_headers
    )
    assert earned.json() == {"can_review": True, "reason": None}

    posted = await client.post(
        f"/api/v1/stores/{store_id}/reviews", json={"rating": 5}, headers=auth_headers
    )
    assert posted.status_code == 201, posted.text

    # Spent: the client stops offering the action instead of showing it and
    # then answering with a 409.
    after = await client.get(
        f"/api/v1/stores/{store_id}/reviews/eligibility", headers=auth_headers
    )
    assert after.json() == {"can_review": False, "reason": "already_reviewed"}


async def test_eligibility_404s_an_unknown_store(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.get(
        "/api/v1/stores/00000000-0000-0000-0000-000000000000/reviews/eligibility",
        headers=auth_headers,
    )
    assert resp.status_code == 404, resp.text


async def test_review_publishes_and_updates_store_aggregate(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    store_id, _ = await _deliver_an_order(client, auth_headers)

    created = await client.post(
        f"/api/v1/stores/{store_id}/reviews",
        json={"rating": 4, "comment": "Tasty jollof"},
        headers=auth_headers,
    )
    assert created.status_code == 201, created.text
    assert created.json()["rating"] == 4

    listed = await client.get(
        f"/api/v1/stores/{store_id}/reviews", headers=auth_headers
    )
    assert [r["comment"] for r in listed.json()] == ["Tasty jollof"]

    # The store's denormalized aggregate reflects the published review.
    stores = await client.get("/api/v1/stores", headers=auth_headers)
    store = next(s for s in stores.json() if s["id"] == store_id)
    assert store["rating_count"] == 1
    assert store["rating_avg"] == 4.0


async def test_double_review_of_same_order_is_rejected(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    store_id, _ = await _deliver_an_order(client, auth_headers)
    body = {"rating": 5}
    first = await client.post(
        f"/api/v1/stores/{store_id}/reviews", json=body, headers=auth_headers
    )
    assert first.status_code == 201
    second = await client.post(
        f"/api/v1/stores/{store_id}/reviews", json=body, headers=auth_headers
    )
    assert second.status_code == 409, second.text


async def test_admin_can_reject_a_review_and_aggregate_recomputes(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    store_id, _ = await _deliver_an_order(client, auth_headers)
    review = (
        await client.post(
            f"/api/v1/stores/{store_id}/reviews", json={"rating": 5}, headers=auth_headers
        )
    ).json()

    rejected = await client.post(
        f"/api/v1/admin/reviews/{review['id']}/moderate?review_status=rejected",
        headers=_ADMIN,
    )
    assert rejected.status_code == 200, rejected.text

    # Hidden from customers and no longer counted.
    listed = await client.get(
        f"/api/v1/stores/{store_id}/reviews", headers=auth_headers
    )
    assert listed.json() == []
    stores = await client.get("/api/v1/stores", headers=auth_headers)
    store = next(s for s in stores.json() if s["id"] == store_id)
    assert store["rating_count"] == 0


async def test_recommendations_surface_popular_and_top_rated(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    store_id, _ = await _deliver_an_order(client, auth_headers)
    await client.post(
        f"/api/v1/stores/{store_id}/reviews", json={"rating": 5}, headers=auth_headers
    )

    recs = await client.get("/api/v1/discovery/recommendations", headers=auth_headers)
    assert recs.status_code == 200, recs.text
    body = recs.json()
    # The ordered item is popular; the reviewed store is top-rated.
    assert any(i["name"] == "Jollof" for i in body["popular_items"])
    assert any(s["id"] == store_id for s in body["top_rated_stores"])
