"""Resetting a forgotten fleet console password.

Before this there was no way back in for anyone who forgot theirs — not the
owner, not an invited member, not even platform support. This mirrors
`test_email_verification.py`'s shape closely: same token machinery, a
different gate and a different landing.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.main import app
from app.modules.email.models import EmailVerification
from app.modules.email.security import hash_token
from tests.conftest import last_email, verification_token

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@contextmanager
def settings_override(**values: object) -> Iterator[None]:
    """Swap in settings for one test — the per-account resend cooldown is a
    real 60 seconds by default, which has to be switched off to test asking
    for a second link. Mirrors `test_email_verification.py`'s own helper."""
    app.dependency_overrides[get_settings] = lambda: Settings(**values)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_settings, None)

_OWNER = {
    "email": "owner@acme.gh",
    "password": "hunter2hunter2",
    "company": "Acme Couriers",
}


async def _register(client: AsyncClient, **overrides: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/fleet/register", json={**_OWNER, **overrides}
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def _request_reset(client: AsyncClient, email: str = _OWNER["email"]) -> None:
    response = await client.post(
        "/api/v1/fleet/password/reset", json={"email": email}
    )
    assert response.status_code == 202, response.text


# -- requesting --------------------------------------------------------------


async def test_requesting_a_reset_mails_a_link(client: AsyncClient) -> None:
    await _register(client)
    await _request_reset(client)
    message = last_email()

    assert message.to == "owner@acme.gh"
    assert "Reset your" in message.subject
    assert "/console/reset-password/?token=" in message.text
    assert "/console/reset-password/?token=" in message.html
    assert "audience=fleet_password_reset" in message.text
    assert "Acme Couriers" in message.text


async def test_requesting_a_reset_for_an_unknown_email_looks_the_same(
    client: AsyncClient,
) -> None:
    """The set of registered emails must not be enumerable by watching which
    requests mail something and which don't."""
    response = await client.post(
        "/api/v1/fleet/password/reset", json={"email": "nobody@nowhere.gh"}
    )
    assert response.status_code == 202, response.text
    assert (
        response.json()["message"]
        == "If that email has a console account, a reset link is on its way."
    )
    # And, unlike a real account, nothing was actually sent.
    from app.providers.email.fake import OUTBOX

    assert OUTBOX == []


async def test_requesting_twice_still_answers_the_same_way(
    client: AsyncClient,
) -> None:
    """A real account that is cooling down after a first request must not
    answer any differently than an unknown one — see the request above."""
    await _register(client)
    await _request_reset(client)
    second = await client.post(
        "/api/v1/fleet/password/reset", json={"email": _OWNER["email"]}
    )
    assert second.status_code == 202, second.text
    assert (
        second.json()["message"]
        == "If that email has a console account, a reset link is on its way."
    )


# -- confirming ---------------------------------------------------------------


async def test_confirming_sets_a_new_password_and_signs_in(
    client: AsyncClient,
) -> None:
    await _register(client)
    await _request_reset(client)
    token = verification_token()

    confirmed = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": token, "new_password": "a-brand-new-password"},
    )
    assert confirmed.status_code == 200, confirmed.text
    body = confirmed.json()
    assert body["access_token"]
    assert body["user"]["email"] == "owner@acme.gh"

    # The old password no longer works...
    old = await client.post("/api/v1/fleet/login", json=_OWNER)
    assert old.status_code == 401, old.text

    # ...and the new one does.
    new = await client.post(
        "/api/v1/fleet/login",
        json={**_OWNER, "password": "a-brand-new-password"},
    )
    assert new.status_code == 200, new.text


async def test_confirming_ends_every_other_session(client: AsyncClient) -> None:
    """The reason someone is here is routinely that a session they don't
    recognise is exactly the problem — it must not survive the reset."""
    headers = await _register(client)
    assert (await client.get("/api/v1/fleet/me", headers=headers)).status_code == 200

    await _request_reset(client)
    await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": verification_token(), "new_password": "a-brand-new-password"},
    )

    stale = await client.get("/api/v1/fleet/me", headers=headers)
    assert stale.status_code == 401, stale.text


async def test_confirming_needs_no_session(client: AsyncClient) -> None:
    """Opened wherever the mail was read — routinely not the browser that
    asked for the reset."""
    await _register(client)
    await _request_reset(client)
    response = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": verification_token(), "new_password": "a-brand-new-password"},
    )
    assert response.status_code == 200, response.text


async def test_a_spent_link_cannot_be_used_again(client: AsyncClient) -> None:
    """Unlike confirming an email twice, this is not idempotent: a second
    presentation of a reset token must never re-arm it."""
    await _register(client)
    await _request_reset(client)
    token = verification_token()

    first = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": token, "new_password": "first-new-password"},
    )
    assert first.status_code == 200, first.text

    second = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": token, "new_password": "second-new-password"},
    )
    assert second.status_code == 422, second.text
    assert "already been used" in second.json()["error"]["message"]


async def test_a_new_request_retires_the_old_link(client: AsyncClient) -> None:
    await _register(client)
    await _request_reset(client)
    stale = verification_token()

    with settings_override(email_verification_resend_cooldown_s=0):
        await _request_reset(client)
    fresh = verification_token()
    assert fresh != stale

    refused = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": stale, "new_password": "a-brand-new-password"},
    )
    assert refused.status_code == 422, refused.text
    assert "already been used" in refused.json()["error"]["message"]

    accepted = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": fresh, "new_password": "a-brand-new-password"},
    )
    assert accepted.status_code == 200, accepted.text


async def test_an_unknown_token_is_refused(client: AsyncClient) -> None:
    response = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": "n0t-a-real-token-at-all", "new_password": "whatever-password"},
    )
    assert response.status_code == 404, response.text


async def test_an_expired_link_is_refused(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    await _register(client)
    await _request_reset(client)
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
        "/api/v1/fleet/password/reset/confirm",
        json={"token": token, "new_password": "a-brand-new-password"},
    )
    assert response.status_code == 422, response.text
    assert "expired" in response.json()["error"]["message"]


async def test_an_email_confirmation_token_cannot_reset_a_password(
    client: AsyncClient,
) -> None:
    """The two links share one table and must not share a purpose — a token
    minted to confirm an address is not a credential to change one."""
    await _register(client)
    from tests.conftest import verification_token as email_token

    response = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": email_token(), "new_password": "a-brand-new-password"},
    )
    assert response.status_code == 404, response.text


async def test_a_short_new_password_is_rejected(client: AsyncClient) -> None:
    await _register(client)
    await _request_reset(client)
    response = await client.post(
        "/api/v1/fleet/password/reset/confirm",
        json={"token": verification_token(), "new_password": "short"},
    )
    assert response.status_code == 422, response.text


# -- landing on the fleet's own subdomain -------------------------------------


async def test_the_link_lands_on_the_fleets_own_subdomain(
    client: AsyncClient,
) -> None:
    """The session a confirmed reset creates is a host-locked cookie, so the
    mailed link must point at the fleet's own console host — not the site's
    apex — once a multi-tenant deployment has one configured."""
    with settings_override(
        admin_api_key="test-admin-key", console_base_domain="fleetos.app"
    ):
        provisioned = await client.post(
            "/api/v1/admin/tenants",
            headers=_ADMIN,
            json={
                "name": "Beta Riders",
                "slug": "beta-riders",
                "owner_email": "owner@beta.gh",
                "plan_tier": "growth",
            },
        )
        assert provisioned.status_code == 201, provisioned.text

        response = await client.post(
            "/api/v1/fleet/password/reset",
            json={"email": "owner@beta.gh", "fleet": "beta-riders"},
        )
        assert response.status_code == 202, response.text

    message = last_email()
    assert "https://beta-riders.fleetos.app/console/reset-password/?token=" in message.text
