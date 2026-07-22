"""Saved Mobile-Money payment methods: CRUD, defaults, and ownership."""
from __future__ import annotations

import uuid

from httpx import AsyncClient

DEV_CODE = "000000"

_METHOD = {
    "provider": "mtn",
    "phone": "+233241111111",
    "account_name": "Kofi Boateng",
}


async def _auth(client: AsyncClient, phone: str) -> dict[str, str]:
    await client.post("/api/v1/auth/otp/request", json={"phone": phone})
    res = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": phone, "code": DEV_CODE}
    )
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


async def test_first_method_becomes_default(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/payment-methods", json=_METHOD, headers=auth_headers
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["is_default"] is True
    assert body["provider"] == "mtn"
    assert "paystack_recipient_code" not in body

    listed = await client.get("/api/v1/payment-methods", headers=auth_headers)
    assert [m["id"] for m in listed.json()] == [body["id"]]


async def test_set_default_flips_previous(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    first = (
        await client.post("/api/v1/payment-methods", json=_METHOD, headers=auth_headers)
    ).json()
    second = (
        await client.post(
            "/api/v1/payment-methods",
            json={**_METHOD, "provider": "vodafone", "phone": "+233502222222"},
            headers=auth_headers,
        )
    ).json()
    assert second["is_default"] is False

    res = await client.post(
        f"/api/v1/payment-methods/{second['id']}/default", headers=auth_headers
    )
    assert res.status_code == 200
    assert res.json()["is_default"] is True

    listed = (await client.get("/api/v1/payment-methods", headers=auth_headers)).json()
    defaults = {m["id"]: m["is_default"] for m in listed}
    assert defaults == {second["id"]: True, first["id"]: False}


async def test_delete_method(client: AsyncClient, auth_headers: dict[str, str]) -> None:
    created = (
        await client.post("/api/v1/payment-methods", json=_METHOD, headers=auth_headers)
    ).json()
    res = await client.delete(
        f"/api/v1/payment-methods/{created['id']}", headers=auth_headers
    )
    assert res.status_code == 204
    listed = (await client.get("/api/v1/payment-methods", headers=auth_headers)).json()
    assert listed == []


async def test_methods_are_private_per_user(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    created = (
        await client.post("/api/v1/payment-methods", json=_METHOD, headers=auth_headers)
    ).json()

    other = await _auth(client, "+233209999999")
    assert (await client.get("/api/v1/payment-methods", headers=other)).json() == []
    stolen = await client.delete(
        f"/api/v1/payment-methods/{created['id']}", headers=other
    )
    assert stolen.status_code == 404
    # The owner still has it.
    listed = (await client.get("/api/v1/payment-methods", headers=auth_headers)).json()
    assert len(listed) == 1


async def test_rejects_unknown_provider(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.post(
        "/api/v1/payment-methods",
        json={**_METHOD, "provider": "mpesa"},
        headers=auth_headers,
    )
    assert res.status_code == 422


async def test_delete_unknown_method_404s(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.delete(
        f"/api/v1/payment-methods/{uuid.uuid4()}", headers=auth_headers
    )
    assert res.status_code == 404
