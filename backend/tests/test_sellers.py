"""Integration tests for the seller portal: auth, store profile and catalog."""
from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import verification_token

_SELLER = {
    "email": "ama@shop.gh",
    "password": "sup3r-secret-pw",
    "store_name": "Ama's Kitchen",
}


async def register_seller(
    client: AsyncClient, *, verify: bool = True, **overrides
) -> dict[str, str]:
    """Register a seller and return an auth header for the portal session.

    Signup mails a confirmation link, and opening the store is gated on it —
    so the default walks that step the way a real seller does, out of the
    (fake) inbox. Pass ``verify=False`` to hold an account at the gate.
    """
    payload = {**_SELLER, **overrides}
    response = await client.post("/api/v1/seller/register", json=payload)
    assert response.status_code == 201, response.text
    token = response.json()["access_token"]
    if verify:
        confirmed = await client.post(
            "/api/v1/seller/verify-email", json={"token": verification_token()}
        )
        assert confirmed.status_code == 200, confirmed.text
    return {"Authorization": f"Bearer {token}"}


async def open_store(client: AsyncClient, headers: dict[str, str]) -> dict:
    """Give the seller's store a pickup location and open it."""
    response = await client.put(
        "/api/v1/seller/store",
        json={
            "address": "Osu — Oxford Street, Accra",
            "lat": 5.5560,
            "lng": -0.1820,
            "is_open": True,
        },
        headers=headers,
    )
    assert response.status_code == 200, response.text
    return response.json()


async def add_item(
    client: AsyncClient, headers: dict[str, str], *, name="Jollof", price=35.0
) -> dict:
    response = await client.post(
        "/api/v1/seller/items",
        json={"name": name, "price": price},
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_register_creates_a_store(client: AsyncClient) -> None:
    headers = await register_seller(client)
    store = await client.get("/api/v1/seller/store", headers=headers)
    assert store.status_code == 200, store.text
    body = store.json()
    assert body["name"] == "Ama's Kitchen"
    assert body["is_open"] is False
    assert body["is_deliverable"] is False


async def test_duplicate_email_is_rejected(client: AsyncClient) -> None:
    await register_seller(client)
    dup = await client.post("/api/v1/seller/register", json=_SELLER)
    assert dup.status_code == 409, dup.text


async def test_login_and_me(client: AsyncClient) -> None:
    await register_seller(client)
    login = await client.post(
        "/api/v1/seller/login",
        json={"email": _SELLER["email"], "password": _SELLER["password"]},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    me = await client.get(
        "/api/v1/seller/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200
    assert me.json()["email"] == _SELLER["email"]


async def test_bad_password_is_unauthorized(client: AsyncClient) -> None:
    await register_seller(client)
    login = await client.post(
        "/api/v1/seller/login",
        json={"email": _SELLER["email"], "password": "wrong-password"},
    )
    assert login.status_code == 401


async def test_cannot_open_without_a_pickup_location(client: AsyncClient) -> None:
    headers = await register_seller(client)
    response = await client.put(
        "/api/v1/seller/store", json={"is_open": True}, headers=headers
    )
    assert response.status_code == 422, response.text


async def test_catalog_crud(client: AsyncClient) -> None:
    headers = await register_seller(client)
    await open_store(client, headers)

    item = await add_item(client, headers, name="Waakye", price=20.0)
    item_id = item["id"]

    listed = await client.get("/api/v1/seller/items", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    updated = await client.put(
        f"/api/v1/seller/items/{item_id}",
        json={"price": 25.0, "is_available": False},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["price"] == 25.0
    assert updated.json()["is_available"] is False

    deleted = await client.delete(
        f"/api/v1/seller/items/{item_id}", headers=headers
    )
    assert deleted.status_code == 204
    assert (await client.get("/api/v1/seller/items", headers=headers)).json() == []


async def test_a_seller_cannot_touch_another_sellers_item(client: AsyncClient) -> None:
    owner = await register_seller(client)
    await open_store(client, owner)
    item = await add_item(client, owner)

    intruder = await register_seller(client, email="kofi@shop.gh")
    # The intruder's own store has no such item → 404 (not confirmed to exist).
    resp = await client.put(
        f"/api/v1/seller/items/{item['id']}",
        json={"price": 1.0},
        headers=intruder,
    )
    assert resp.status_code == 404


async def test_customer_browse_only_sees_open_stores_and_available_items(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller = await register_seller(client)
    # Not open yet → not listed.
    assert (await client.get("/api/v1/stores", headers=auth_headers)).json() == []

    await open_store(client, seller)
    await add_item(client, seller, name="Jollof", price=35.0)
    hidden = await add_item(client, seller, name="Sold out", price=10.0)
    await client.put(
        f"/api/v1/seller/items/{hidden['id']}",
        json={"is_available": False},
        headers=seller,
    )

    stores = await client.get("/api/v1/stores", headers=auth_headers)
    assert stores.status_code == 200
    assert len(stores.json()) == 1
    store_id = stores.json()[0]["id"]

    detail = await client.get(f"/api/v1/stores/{store_id}", headers=auth_headers)
    assert detail.status_code == 200
    names = [i["name"] for i in detail.json()["items"]]
    assert names == ["Jollof"]  # the unavailable item is hidden from customers
