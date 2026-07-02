"""Integration tests for the users module."""
from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import DEV_CODE, TEST_PHONE


async def test_delete_me_requires_auth(client: AsyncClient) -> None:
    response = await client.delete("/api/v1/users/me")
    assert response.status_code == 401


async def test_delete_me_removes_account(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    response = await client.delete("/api/v1/users/me", headers=auth_headers)
    assert response.status_code == 204

    # The still-valid token no longer resolves to a user.
    response = await client.get("/api/v1/users/me", headers=auth_headers)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


async def test_delete_me_frees_phone_for_reregistration(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    await client.patch(
        "/api/v1/users/me", headers=auth_headers, json={"name": "Original"}
    )
    old_id = (await client.get("/api/v1/users/me", headers=auth_headers)).json()["id"]

    response = await client.delete("/api/v1/users/me", headers=auth_headers)
    assert response.status_code == 204

    await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    response = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": TEST_PHONE, "code": DEV_CODE}
    )
    assert response.status_code == 200
    user = response.json()["user"]
    assert user["id"] != old_id
    assert user["name"] is None
    assert user["role"] == "sender"
