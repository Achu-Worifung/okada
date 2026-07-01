"""Integration tests for authentication."""
from __future__ import annotations

from httpx import AsyncClient

from tests.conftest import DEV_CODE, TEST_PHONE


async def test_otp_request_accepted(client: AsyncClient) -> None:
    response = await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    assert response.status_code == 202
    assert response.json() == {"status": "code_sent"}


async def test_verify_returns_token_and_user(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    response = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": TEST_PHONE, "code": DEV_CODE}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["phone"] == TEST_PHONE
    assert body["user"]["role"] == "sender"


async def test_verify_rejects_bad_code(client: AsyncClient) -> None:
    await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    response = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": TEST_PHONE, "code": "999999"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_me_requires_auth(client: AsyncClient) -> None:
    response = await client.get("/api/v1/users/me")
    assert response.status_code == 401


async def test_me_returns_profile(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    response = await client.get("/api/v1/users/me", headers=auth_headers)
    assert response.status_code == 200
    assert response.json()["phone"] == TEST_PHONE
