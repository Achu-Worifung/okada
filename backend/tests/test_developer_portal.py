"""Integration tests for the self-serve developer portal.

Covers the whole loop a partner actually walks: sign up, mint a key, use that key
against the Partner API, see the delivery back in the portal, and revoke.
"""
from __future__ import annotations

import pytest_asyncio
from httpx import AsyncClient

from tests.conftest import verification_token

_SIGNUP = {
    "email": "dev@acme.gh",
    "password": "correct-horse-battery",
    "company": "Acme Shop",
}

_BOOKING = {
    "pickup_address": "Osu — Oxford Street, Accra",
    "pickup_lat": 5.5560,
    "pickup_lng": -0.1820,
    "dropoff_address": "East Legon — A&C Mall, Accra",
    "dropoff_lat": 5.6360,
    "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama Mensah",
    "recipient_phone": "+233209876543",
    # Deliveries are prepaid; the account must have MoMo registered to book.
    "payment_method": "paystack",
}


async def _register(
    client: AsyncClient, *, verify: bool = True, **overrides: str
) -> dict:
    """Sign up, and — by default — confirm the address out of the fake inbox.

    Minting a key is gated on a confirmed email, so the default walks the same
    two steps a real partner does. Pass ``verify=False`` to hold an account at
    that gate.
    """
    response = await client.post(
        "/api/v1/developer/register", json={**_SIGNUP, **overrides}
    )
    assert response.status_code == 201, response.text
    if verify:
        confirmed = await client.post(
            "/api/v1/developer/verify-email", json={"token": verification_token()}
        )
        assert confirmed.status_code == 200, confirmed.text
    return response.json()


async def _register_billing(client: AsyncClient, headers: dict[str, str]) -> dict:
    """Give an account something to be debited. Bookings are refused without it."""
    response = await client.post(
        "/api/v1/developer/payment-methods",
        json={
            "provider": "mtn",
            "phone": "+233241112222",
            "account_name": "Acme Shop Ltd",
        },
        headers=headers,
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest_asyncio.fixture
async def dev_headers(client: AsyncClient) -> dict[str, str]:
    body = await _register(client)
    return {"Authorization": f"Bearer {body['access_token']}"}


# -- accounts -------------------------------------------------------------


async def test_register_returns_session_and_account(client: AsyncClient) -> None:
    body = await _register(client)
    assert body["token_type"] == "bearer"
    assert body["developer"]["email"] == "dev@acme.gh"
    assert body["developer"]["company"] == "Acme Shop"
    assert "password" not in body["developer"]
    assert "password_hash" not in body["developer"]


async def test_register_rejects_duplicate_email_case_insensitively(
    client: AsyncClient,
) -> None:
    await _register(client)
    response = await client.post(
        "/api/v1/developer/register", json={**_SIGNUP, "email": "DEV@Acme.GH"}
    )
    assert response.status_code == 409


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/developer/register", json={**_SIGNUP, "password": "short"}
    )
    assert response.status_code == 422


async def test_login_round_trip(client: AsyncClient) -> None:
    await _register(client)
    response = await client.post(
        "/api/v1/developer/login",
        json={"email": " Dev@Acme.gh ", "password": _SIGNUP["password"]},
    )
    assert response.status_code == 200
    assert response.json()["developer"]["email"] == "dev@acme.gh"


async def test_login_rejects_wrong_password(client: AsyncClient) -> None:
    await _register(client)
    response = await client.post(
        "/api/v1/developer/login",
        json={"email": _SIGNUP["email"], "password": "not-the-password"},
    )
    assert response.status_code == 401


async def test_login_for_unknown_email_is_indistinguishable(
    client: AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/developer/login",
        json={"email": "nobody@acme.gh", "password": _SIGNUP["password"]},
    )
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Email or password is incorrect."


async def test_me_requires_a_session(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/developer/me")).status_code == 401


async def test_app_session_cannot_reach_the_portal(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A sender's phone-OTP token is scoped to the app, not to key management."""
    response = await client.get("/api/v1/developer/keys", headers=auth_headers)
    assert response.status_code == 401


async def test_portal_session_cannot_act_as_an_app_user(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    """And the reverse: a portal token is not an app login."""
    response = await client.get("/api/v1/users/me", headers=dev_headers)
    assert response.status_code == 401


# -- keys -----------------------------------------------------------------


async def test_new_account_has_no_keys(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    response = await client.get("/api/v1/developer/keys", headers=dev_headers)
    assert response.status_code == 200
    assert response.json() == []


async def test_create_key_returns_the_secret_once(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/developer/keys", json={"label": "Production"}, headers=dev_headers
    )
    assert created.status_code == 201
    body = created.json()
    assert body["api_key"].startswith("sk_live_")
    assert body["key_prefix"] == body["api_key"][:14]

    listed = (
        await client.get("/api/v1/developer/keys", headers=dev_headers)
    ).json()
    assert len(listed) == 1
    assert listed[0]["label"] == "Production"
    assert "api_key" not in listed[0]
    assert "webhook_secret" not in listed[0]


async def test_key_from_the_portal_works_against_the_partner_api(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    key = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "Production"}, headers=dev_headers
        )
    ).json()["api_key"]
    await _register_billing(client, dev_headers)

    response = await client.post(
        "/api/v1/partner/deliveries",
        json=_BOOKING,
        headers={"Authorization": f"Bearer {key}"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"


async def test_deliveries_are_shared_across_an_account_s_keys(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    """Every key on an account books as the same partner, so rotating one does
    not hide the history booked with the other."""
    first = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "Old"}, headers=dev_headers
        )
    ).json()["api_key"]
    second = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "New"}, headers=dev_headers
        )
    ).json()["api_key"]

    await _register_billing(client, dev_headers)
    booked = await client.post(
        "/api/v1/partner/deliveries",
        json=_BOOKING,
        headers={"Authorization": f"Bearer {first}"},
    )
    assert booked.status_code == 201
    delivery_id = booked.json()["id"]

    visible = await client.get(
        "/api/v1/partner/deliveries", headers={"Authorization": f"Bearer {second}"}
    )
    assert [d["id"] for d in visible.json()] == [delivery_id]

    # And from the portal itself, which reads the same account-owned records.
    from_portal = await client.get(
        "/api/v1/developer/deliveries", headers=dev_headers
    )
    assert [d["id"] for d in from_portal.json()] == [delivery_id]


async def test_revoked_key_stops_authenticating(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    created = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "Temp"}, headers=dev_headers
        )
    ).json()

    revoked = await client.delete(
        f"/api/v1/developer/keys/{created['id']}", headers=dev_headers
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked_at"] is not None

    response = await client.get(
        "/api/v1/partner/deliveries",
        headers={"Authorization": f"Bearer {created['api_key']}"},
    )
    assert response.status_code == 401


async def test_cannot_touch_another_account_s_key(client: AsyncClient) -> None:
    mine = await _register(client)
    theirs = await _register(client, email="other@shop.gh")

    key = (
        await client.post(
            "/api/v1/developer/keys",
            json={"label": "Mine"},
            headers={"Authorization": f"Bearer {mine['access_token']}"},
        )
    ).json()

    intruder = {"Authorization": f"Bearer {theirs['access_token']}"}
    assert (
        await client.delete(f"/api/v1/developer/keys/{key['id']}", headers=intruder)
    ).status_code == 404
    assert (
        await client.put(
            f"/api/v1/developer/keys/{key['id']}/webhook",
            json={"webhook_url": "https://evil.example/hook"},
            headers=intruder,
        )
    ).status_code == 404
    assert (
        await client.get("/api/v1/developer/keys", headers=intruder)
    ).json() == []


# -- webhooks -------------------------------------------------------------


async def test_setting_a_webhook_returns_a_secret_and_rotates_it(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    key = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "Production"}, headers=dev_headers
        )
    ).json()

    first = await client.put(
        f"/api/v1/developer/keys/{key['id']}/webhook",
        json={"webhook_url": "https://acme.example/hooks/okadadrop"},
        headers=dev_headers,
    )
    assert first.status_code == 200
    assert first.json()["webhook_url"] == "https://acme.example/hooks/okadadrop"
    secret = first.json()["webhook_secret"]
    assert secret

    second = await client.put(
        f"/api/v1/developer/keys/{key['id']}/webhook",
        json={"webhook_url": "https://acme.example/hooks/v2"},
        headers=dev_headers,
    )
    assert second.json()["webhook_secret"] != secret

    cleared = await client.put(
        f"/api/v1/developer/keys/{key['id']}/webhook",
        json={"webhook_url": None},
        headers=dev_headers,
    )
    assert cleared.json() == {"webhook_url": None, "webhook_secret": None}


async def test_key_can_be_created_with_a_webhook_up_front(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/developer/keys",
        json={"label": "Production", "webhook_url": "https://acme.example/hooks/okadadrop"},
        headers=dev_headers,
    )
    assert created.status_code == 201
    assert created.json()["webhook_secret"]


# -- billing --------------------------------------------------------------
#
# Registering billing has to be reachable from the portal too: a developer who
# has just signed up may not have minted a key yet, and the Partner API is the
# only other way in.

_MOMO = {
    "provider": "mtn",
    "phone": "+233241112222",
    "account_name": "Acme Shop Ltd",
}


async def test_portal_registers_billing_for_the_account(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    created = await client.post(
        "/api/v1/developer/payment-methods", json=_MOMO, headers=dev_headers
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_default"] is True

    listed = await client.get(
        "/api/v1/developer/payment-methods", headers=dev_headers
    )
    assert [m["id"] for m in listed.json()] == [created.json()["id"]]

    deleted = await client.delete(
        f"/api/v1/developer/payment-methods/{created.json()['id']}",
        headers=dev_headers,
    )
    assert deleted.status_code == 204


async def test_billing_registered_in_the_portal_pays_api_bookings(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    """The two surfaces are one account: register in the browser, book from the
    server, and the booking finds the account without naming it."""
    await _register_billing(client, dev_headers)
    key = (
        await client.post(
            "/api/v1/developer/keys", json={"label": "Production"}, headers=dev_headers
        )
    ).json()["api_key"]

    await _register_billing(client, dev_headers)
    booked = await client.post(
        "/api/v1/partner/deliveries",
        json=_BOOKING,
        headers={"Authorization": f"Bearer {key}"},
    )
    assert booked.status_code == 201, booked.text
    assert booked.json()["payment_status"] == "paid"


async def test_portal_billing_is_isolated_between_accounts(
    client: AsyncClient, dev_headers: dict[str, str]
) -> None:
    await client.post(
        "/api/v1/developer/payment-methods", json=_MOMO, headers=dev_headers
    )
    other = await _register(client, email="other@acme.gh")
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}

    listed = await client.get(
        "/api/v1/developer/payment-methods", headers=other_headers
    )
    assert listed.json() == []
