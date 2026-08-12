"""Portal email verification: the link, the gates it opens, and its limits.

Both portals share one token implementation, so the token rules (single use,
expiry, supersession, audience isolation) are exercised once through the
developer endpoints and only the *gate* is checked on each side — that is the
part that genuinely differs.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.email.models import EmailVerification
from app.modules.email.security import hash_token
from tests.conftest import last_email, verification_token

_DEV = {
    "email": "dev@acme.gh",
    "password": "correct-horse-battery",
    "company": "Acme Shop",
}
_SELLER = {
    "email": "ama@shop.gh",
    "password": "sup3r-secret-pw",
    "store_name": "Ama's Kitchen",
}
_PICKUP = {
    "address": "Osu — Oxford Street, Accra",
    "lat": 5.5560,
    "lng": -0.1820,
}


@contextmanager
def settings_override(**values: object) -> Iterator[None]:
    """Swap in settings for one test. The per-account resend cooldown is a real
    60 seconds by default, which is the behaviour worth testing — and the thing
    that has to be switched off to test anything downstream of a second link."""
    app.dependency_overrides[get_settings] = lambda: Settings(**values)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)


async def _register_dev(client: AsyncClient, **overrides: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/developer/register", json={**_DEV, **overrides}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _register_seller(client: AsyncClient, **overrides: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/seller/register", json={**_SELLER, **overrides}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# -- the email itself ------------------------------------------------------


async def test_signup_mails_a_confirmation_link(client: AsyncClient) -> None:
    await _register_dev(client)
    message = last_email()

    assert message.to == "dev@acme.gh"
    assert "Confirm your email" in message.subject
    # Both parts carry the link. The plain-text one is not an afterthought: it
    # is what a cheap mail client actually renders.
    assert "/verify-email/?token=" in message.text
    assert "/verify-email/?token=" in message.html
    assert "audience=developer" in message.text
    # The company name reached the copy, and the shell wrapped it.
    assert "Acme Shop" in message.text
    assert message.html.startswith("<!doctype html>")


async def test_seller_signup_mails_its_own_copy(client: AsyncClient) -> None:
    await _register_seller(client)
    message = last_email()

    assert message.to == "ama@shop.gh"
    assert "open your store" in message.subject
    assert "audience=seller" in message.text
    assert "Ama's Kitchen" in message.text
    # A store name with an apostrophe survives escaping intact in the HTML.
    assert "Ama&#x27;s Kitchen" in message.html


async def test_the_html_never_carries_an_unescaped_store_name(
    client: AsyncClient,
) -> None:
    await _register_seller(client, store_name="Ama <script>alert(1)</script>")
    html = last_email().html
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


# -- confirming ------------------------------------------------------------


async def test_confirming_verifies_the_account_and_sends_the_welcome(
    client: AsyncClient,
) -> None:
    headers = await _register_dev(client)
    assert (await client.get("/api/v1/developer/me", headers=headers)).json()[
        "email_verified"
    ] is False

    confirmed = await client.post(
        "/api/v1/developer/verify-email", json={"token": verification_token()}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["email_verified"] is True

    me = await client.get("/api/v1/developer/me", headers=headers)
    assert me.json()["email_verified"] is True
    assert me.json()["email_verified_at"] is not None

    # And the account was told, in writing, that its address is now live.
    welcome = last_email()
    assert welcome.subject == "Your OkadaDrop developer account is live"
    assert "/developers/dashboard/" in welcome.text


async def test_confirming_needs_no_session(client: AsyncClient) -> None:
    """The link is opened wherever the mail was read, which is routinely not
    the browser that signed up."""
    await _register_dev(client)
    response = await client.post(
        "/api/v1/developer/verify-email", json={"token": verification_token()}
    )
    assert response.status_code == 200


async def test_confirming_twice_is_idempotent(client: AsyncClient) -> None:
    """A second click, or a mail client that pre-fetched the link. The account
    is verified either way, so this is success rather than an error."""
    await _register_dev(client)
    token = verification_token()
    first = await client.post("/api/v1/developer/verify-email", json={"token": token})
    second = await client.post("/api/v1/developer/verify-email", json={"token": token})
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["email_verified"] is True


async def test_an_unknown_token_is_refused(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/developer/verify-email", json={"token": "n0t-a-real-token-at-all"}
    )
    assert response.status_code == 404


async def test_a_sellers_link_cannot_confirm_a_developer(
    client: AsyncClient,
) -> None:
    """Wrong audience reads as unknown: one address can legitimately be both a
    shop and a partner, and confirming one must not verify the other."""
    await _register_seller(client)
    token = verification_token()

    crossed = await client.post(
        "/api/v1/developer/verify-email", json={"token": token}
    )
    assert crossed.status_code == 404

    # ...and the token is unspent, so the seller's own link still works.
    proper = await client.post("/api/v1/seller/verify-email", json={"token": token})
    assert proper.status_code == 200


async def test_an_expired_link_is_refused(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    await _register_dev(client)
    token = verification_token()

    async with sessionmaker() as session:
        row = (
            await session.execute(
                select(EmailVerification).where(
                    EmailVerification.token_hash == hash_token(token)
                )
            )
        ).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
        await session.commit()

    response = await client.post(
        "/api/v1/developer/verify-email", json={"token": token}
    )
    assert response.status_code == 422
    assert "expired" in response.json()["error"]["message"]


async def test_a_new_link_retires_the_old_one(client: AsyncClient) -> None:
    """Two live links for one address means a forwarded mail still works after
    the owner has asked for a fresh one."""
    headers = await _register_dev(client)
    stale = verification_token()

    with settings_override(email_verification_resend_cooldown_s=0):
        resent = await client.post(
            "/api/v1/developer/verify-email/send", headers=headers
        )
        assert resent.status_code == 202, resent.text
        assert resent.json()["email"] == "dev@acme.gh"
        assert resent.json()["expires_in_hours"] == 24

    fresh = verification_token()
    assert fresh != stale

    refused = await client.post(
        "/api/v1/developer/verify-email", json={"token": stale}
    )
    assert refused.status_code == 422
    assert "already been used" in refused.json()["error"]["message"]

    assert (
        await client.post("/api/v1/developer/verify-email", json={"token": fresh})
    ).status_code == 200


# -- resending -------------------------------------------------------------


async def test_resend_is_cooled_down_per_account(client: AsyncClient) -> None:
    """Signup has just mailed one; a jammed button must not put six in an inbox."""
    headers = await _register_dev(client)
    response = await client.post(
        "/api/v1/developer/verify-email/send", headers=headers
    )
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


async def test_resend_needs_a_session(client: AsyncClient) -> None:
    """Unlike confirming. Anyone may spend a link they were sent; only the
    account holder may cause another one to be sent."""
    assert (
        await client.post("/api/v1/developer/verify-email/send")
    ).status_code == 401


async def test_resend_on_a_confirmed_account_is_refused(
    client: AsyncClient,
) -> None:
    headers = await _register_dev(client)
    await client.post(
        "/api/v1/developer/verify-email", json={"token": verification_token()}
    )
    with settings_override(email_verification_resend_cooldown_s=0):
        response = await client.post(
            "/api/v1/developer/verify-email/send", headers=headers
        )
    assert response.status_code == 422
    assert "already confirmed" in response.json()["error"]["message"]


# -- what a confirmed address unlocks --------------------------------------


async def test_an_unverified_developer_cannot_mint_a_key(
    client: AsyncClient,
) -> None:
    headers = await _register_dev(client)
    refused = await client.post(
        "/api/v1/developer/keys", json={"label": "Production"}, headers=headers
    )
    assert refused.status_code == 403
    assert "Confirm your email" in refused.json()["error"]["message"]

    # Everything else about the account stays open — walling a new partner out
    # of their own dashboard teaches them nothing.
    assert (await client.get("/api/v1/developer/keys", headers=headers)).status_code == 200
    assert (
        await client.post(
            "/api/v1/developer/payment-methods",
            json={
                "provider": "mtn",
                "phone": "+233241112222",
                "account_name": "Acme Shop Ltd",
            },
            headers=headers,
        )
    ).status_code == 201

    await client.post(
        "/api/v1/developer/verify-email", json={"token": verification_token()}
    )
    minted = await client.post(
        "/api/v1/developer/keys", json={"label": "Production"}, headers=headers
    )
    assert minted.status_code == 201, minted.text


async def test_an_unverified_seller_cannot_open_the_store(
    client: AsyncClient,
) -> None:
    headers = await _register_seller(client)

    # The pickup location — and the whole catalog — stay editable meanwhile.
    located = await client.put(
        "/api/v1/seller/store", json=_PICKUP, headers=headers
    )
    assert located.status_code == 200, located.text
    assert located.json()["is_deliverable"] is True
    assert (
        await client.post(
            "/api/v1/seller/items", json={"name": "Jollof", "price": 35.0},
            headers=headers,
        )
    ).status_code == 201

    refused = await client.put(
        "/api/v1/seller/store", json={"is_open": True}, headers=headers
    )
    assert refused.status_code == 403
    assert "Confirm your email" in refused.json()["error"]["message"]

    await client.post(
        "/api/v1/seller/verify-email", json={"token": verification_token()}
    )
    opened = await client.put(
        "/api/v1/seller/store", json={"is_open": True}, headers=headers
    )
    assert opened.status_code == 200, opened.text
    assert opened.json()["is_open"] is True


async def test_the_gate_can_be_switched_off_outside_production(
    client: AsyncClient,
) -> None:
    """``REQUIRE_EMAIL_VERIFICATION=false`` is a dev convenience — and one that
    production ignores (see Settings.email_verification_enforced)."""
    headers = await _register_dev(client)
    with settings_override(require_email_verification=False):
        minted = await client.post(
            "/api/v1/developer/keys", json={"label": "Local"}, headers=headers
        )
    assert minted.status_code == 201, minted.text


@pytest.mark.parametrize("environment", ["production"])
def test_production_enforces_verification_whatever_the_flag_says(
    environment: str,
) -> None:
    settings = Settings(
        environment=environment, require_email_verification=False
    )
    assert settings.email_verification_enforced is True
