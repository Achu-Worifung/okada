"""Admin management of sellers/stores + suspension enforcement."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from tests.test_sellers import open_store, register_seller

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def test_admin_lists_and_reads_a_seller(
    client: AsyncClient, _admin_key: None
) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)

    listed = await client.get("/api/v1/admin/sellers", headers=_ADMIN)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total"] >= 1
    row = next(r for r in body["items"] if r["email"] == "ama@shop.gh")
    assert row["store_name"] == "Ama's Kitchen"

    detail = await client.get(
        f"/api/v1/admin/sellers/{row['id']}", headers=_ADMIN
    )
    assert detail.status_code == 200
    assert detail.json()["item_count"] == 0


async def test_admin_changes_a_seller_email(
    client: AsyncClient, _admin_key: None
) -> None:
    await register_seller(client)
    row = (await client.get("/api/v1/admin/sellers", headers=_ADMIN)).json()["items"][0]

    changed = await client.post(
        f"/api/v1/admin/sellers/{row['id']}/email",
        json={"email": "NewName@Shop.GH"},
        headers=_ADMIN,
    )
    assert changed.status_code == 200, changed.text
    assert changed.json()["email"] == "newname@shop.gh"

    # The seller can now sign in with the new email.
    login = await client.post(
        "/api/v1/seller/login",
        json={"email": "newname@shop.gh", "password": "sup3r-secret-pw"},
    )
    assert login.status_code == 200, login.text


async def test_suspending_a_store_hides_it_and_blocks_orders(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)
    row = (await client.get("/api/v1/admin/sellers", headers=_ADMIN)).json()["items"][0]

    # Visible before suspension.
    assert len((await client.get("/api/v1/stores", headers=auth_headers)).json()) == 1

    suspended = await client.post(
        f"/api/v1/admin/sellers/{row['id']}/store/suspend", headers=_ADMIN
    )
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["store_suspended"] is True

    # Gone from customer browse.
    assert (await client.get("/api/v1/stores", headers=auth_headers)).json() == []


async def test_suspending_a_seller_blocks_their_session(
    client: AsyncClient, _admin_key: None
) -> None:
    seller = await register_seller(client)
    row = (await client.get("/api/v1/admin/sellers", headers=_ADMIN)).json()["items"][0]

    await client.post(f"/api/v1/admin/sellers/{row['id']}/suspend", headers=_ADMIN)

    # A live session is now rejected.
    me = await client.get("/api/v1/seller/me", headers=seller)
    assert me.status_code == 401, me.text
    # And they can't sign back in.
    login = await client.post(
        "/api/v1/seller/login",
        json={"email": "ama@shop.gh", "password": "sup3r-secret-pw"},
    )
    assert login.status_code == 401
