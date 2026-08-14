"""Store logo/banner/item-photo upload + public serve, and store categories."""
from __future__ import annotations

import io

from httpx import AsyncClient

from tests.test_sellers import add_item, open_store, register_seller

# A 1x1 PNG — smallest valid image the content-type check accepts.
_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)


def _file(name: str = "img.png") -> dict:
    return {"file": (name, io.BytesIO(_PNG), "image/png")}


async def test_store_logo_and_banner_round_trip(client: AsyncClient) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)

    logo = await client.put(
        "/api/v1/seller/store/logo", files=_file(), headers=seller
    )
    assert logo.status_code == 200, logo.text
    assert logo.json()["logo_path"] is not None

    banner = await client.put(
        "/api/v1/seller/store/banner", files=_file(), headers=seller
    )
    assert banner.status_code == 200, banner.text
    store_id = banner.json()["id"]
    assert banner.json()["banner_path"] is not None

    # Public serve — no auth header.
    served_logo = await client.get(f"/api/v1/stores/{store_id}/logo")
    assert served_logo.status_code == 200
    assert served_logo.content == _PNG
    assert served_logo.headers["content-type"] == "image/png"

    served_banner = await client.get(f"/api/v1/stores/{store_id}/banner")
    assert served_banner.status_code == 200
    assert served_banner.content == _PNG


async def test_store_logo_and_banner_can_be_taken_down(client: AsyncClient) -> None:
    """A wrong photo needs a way out that isn't "upload a different one"."""
    seller = await register_seller(client)
    await open_store(client, seller)

    await client.put("/api/v1/seller/store/logo", files=_file(), headers=seller)
    await client.put("/api/v1/seller/store/banner", files=_file(), headers=seller)

    cleared = await client.delete("/api/v1/seller/store/logo", headers=seller)
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["logo_path"] is None
    # Taking the logo down leaves the banner alone.
    assert cleared.json()["banner_path"] is not None

    store_id = cleared.json()["id"]
    assert (await client.get(f"/api/v1/stores/{store_id}/logo")).status_code == 404

    cleared_banner = await client.delete(
        "/api/v1/seller/store/banner", headers=seller
    )
    assert cleared_banner.status_code == 200, cleared_banner.text
    assert cleared_banner.json()["banner_path"] is None

    # Idempotent: removing what is already gone is not an error.
    again = await client.delete("/api/v1/seller/store/logo", headers=seller)
    assert again.status_code == 200, again.text
    assert again.json()["logo_path"] is None


async def test_removing_an_image_needs_the_owning_seller(client: AsyncClient) -> None:
    owner = await register_seller(client)
    await open_store(client, owner)
    await client.put("/api/v1/seller/store/logo", files=_file(), headers=owner)

    assert (await client.delete("/api/v1/seller/store/logo")).status_code == 401

    stranger = await register_seller(
        client, email="kofi@shop.gh", store_name="Kofi's Electricals"
    )
    await open_store(client, stranger)
    # The stranger's own store is untouched by the owner's logo, and clearing
    # theirs must not reach across accounts.
    mine = await client.delete("/api/v1/seller/store/logo", headers=stranger)
    assert mine.status_code == 200
    assert mine.json()["logo_path"] is None

    still_there = await client.get("/api/v1/seller/store", headers=owner)
    assert still_there.json()["logo_path"] is not None


async def test_item_photo_round_trip(client: AsyncClient) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)
    item = await add_item(client, seller)

    up = await client.put(
        f"/api/v1/seller/items/{item['id']}/photo", files=_file(), headers=seller
    )
    assert up.status_code == 200, up.text
    assert up.json()["photo_path"] is not None

    served = await client.get(f"/api/v1/stores/items/{item['id']}/photo")
    assert served.status_code == 200
    assert served.content == _PNG


async def test_missing_image_is_404(client: AsyncClient) -> None:
    seller = await register_seller(client)
    store = (await client.get("/api/v1/seller/store", headers=seller)).json()
    resp = await client.get(f"/api/v1/stores/{store['id']}/logo")
    assert resp.status_code == 404


async def test_non_image_upload_is_rejected(client: AsyncClient) -> None:
    seller = await register_seller(client)
    resp = await client.put(
        "/api/v1/seller/store/logo",
        files={"file": ("evil.exe", io.BytesIO(b"MZ..."), "application/x-msdownload")},
        headers=seller,
    )
    assert resp.status_code == 422, resp.text


async def test_store_category_persists_and_shows_to_customers(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)
    updated = await client.put(
        "/api/v1/seller/store", json={"category": "restaurant"}, headers=seller
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["category"] == "restaurant"

    stores = await client.get("/api/v1/stores", headers=auth_headers)
    assert stores.json()[0]["category"] == "restaurant"


async def test_item_category_persists(client: AsyncClient) -> None:
    seller = await register_seller(client)
    await open_store(client, seller)
    created = await client.post(
        "/api/v1/seller/items",
        json={"name": "Paracetamol", "price": 5.0, "category": "pharmacy"},
        headers=seller,
    )
    assert created.status_code == 201, created.text
    assert created.json()["category"] == "pharmacy"
