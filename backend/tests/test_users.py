"""Integration tests for the users module."""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.modules.users.models import PHONE_MAX_LENGTH, synthetic_phone
from tests.conftest import DEV_CODE, TEST_PHONE


@pytest.mark.parametrize("prefix", ["api_", "seller_"])
def test_synthetic_phones_fit_the_column(prefix: str) -> None:
    # SQLite ignores VARCHAR lengths, so an overlong value only fails in
    # Postgres at runtime — assert the size here instead.
    phone = synthetic_phone(prefix)
    assert phone.startswith(prefix)
    assert len(prefix) < len(phone) <= PHONE_MAX_LENGTH


def test_synthetic_phone_rejects_a_prefix_that_crowds_out_the_random_tail() -> None:
    with pytest.raises(ValueError):
        synthetic_phone("a" * (PHONE_MAX_LENGTH - 4))


async def test_delete_me_requires_auth(client: AsyncClient) -> None:
    response = await client.delete("/api/v1/users/me")
    assert response.status_code == 401


async def test_new_user_has_not_accepted_terms(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    assert me["terms_accepted_version"] is None
    assert me["terms_accepted_at"] is None


async def test_accepting_terms_is_recorded_on_the_profile(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    accepted = await client.post(
        "/api/v1/users/me/terms",
        headers=auth_headers,
        json={"version": "2026-08-05"},
    )
    assert accepted.status_code == 200, accepted.text
    body = accepted.json()
    assert body["terms_accepted_version"] == "2026-08-05"
    assert body["terms_accepted_at"] is not None

    # And it rides along on the profile for the next cold start.
    me = (await client.get("/api/v1/users/me", headers=auth_headers)).json()
    assert me["terms_accepted_version"] == "2026-08-05"


async def test_accepting_terms_requires_a_version(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    resp = await client.post(
        "/api/v1/users/me/terms", headers=auth_headers, json={"version": ""}
    )
    assert resp.status_code == 422, resp.text


async def test_accepting_terms_requires_auth(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/users/me/terms", json={"version": "2026-08-05"}
    )
    assert resp.status_code == 401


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
