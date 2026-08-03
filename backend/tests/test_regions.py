"""Service regions: the signup list, rider assignment, and the per-region cap."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    resp = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": "000000"}
    )
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


async def _create_region(client: AsyncClient, **body) -> dict:
    resp = await client.post("/api/v1/admin/regions", headers=_ADMIN, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_public_list_shows_active_regions_with_fill(
    client: AsyncClient, auth_headers: dict[str, str], _admin_key: None
) -> None:
    await _create_region(client, name="Greater Accra", slug="greater-accra")
    await _create_region(client, name="Retired", slug="retired", is_active=False)

    resp = await client.get("/api/v1/regions", headers=auth_headers)
    assert resp.status_code == 200, resp.text
    regions = resp.json()
    # Only the active one is offered at signup.
    assert [r["slug"] for r in regions] == ["greater-accra"]
    only = regions[0]
    assert only["rider_count"] == 0
    assert only["accepting_riders"] is True
    # No override → the platform default cap applies.
    assert only["rider_cap"] == get_settings().default_region_rider_cap


async def test_rider_can_pick_a_region(
    client: AsyncClient, _admin_key: None
) -> None:
    region = await _create_region(client, name="Tema", slug="tema")
    rider = await _auth(client, "+233240000001")

    resp = await client.post(
        "/api/v1/riders/region", headers=rider, json={"region_id": region["id"]}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["region_id"] == region["id"]


async def test_region_cap_blocks_further_riders(
    client: AsyncClient, _admin_key: None
) -> None:
    region = await _create_region(client, name="Osu", slug="osu", rider_cap=1)
    first = await _auth(client, "+233240000010")
    second = await _auth(client, "+233240000011")

    ok = await client.post(
        "/api/v1/riders/region", headers=first, json={"region_id": region["id"]}
    )
    assert ok.status_code == 200, ok.text

    full = await client.post(
        "/api/v1/riders/region", headers=second, json={"region_id": region["id"]}
    )
    assert full.status_code == 409, full.text
    assert full.json()["error"]["code"] == "conflict"

    # Re-picking the same region is idempotent — never double-counts the rider.
    again = await client.post(
        "/api/v1/riders/region", headers=first, json={"region_id": region["id"]}
    )
    assert again.status_code == 200, again.text

    # And the admin list reflects one rider in the region.
    admin = await client.get("/api/v1/admin/regions", headers=_ADMIN)
    row = next(r for r in admin.json() if r["id"] == region["id"])
    assert row["rider_count"] == 1


async def test_admin_can_raise_a_cap_to_reopen_a_region(
    client: AsyncClient, _admin_key: None
) -> None:
    region = await _create_region(client, name="Spintex", slug="spintex", rider_cap=1)
    first = await _auth(client, "+233240000020")
    second = await _auth(client, "+233240000021")
    await client.post(
        "/api/v1/riders/region", headers=first, json={"region_id": region["id"]}
    )

    # Full at cap 1…
    blocked = await client.post(
        "/api/v1/riders/region", headers=second, json={"region_id": region["id"]}
    )
    assert blocked.status_code == 409

    # …raise the cap, and the second rider gets in.
    upd = await client.patch(
        f"/api/v1/admin/regions/{region['id']}", headers=_ADMIN, json={"rider_cap": 2}
    )
    assert upd.status_code == 200, upd.text
    retry = await client.post(
        "/api/v1/riders/region", headers=second, json={"region_id": region["id"]}
    )
    assert retry.status_code == 200, retry.text


async def test_regions_require_auth(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/regions")).status_code == 401
