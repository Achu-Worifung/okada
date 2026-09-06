"""Standing a new fleet up through ``POST /admin/tenants``.

The one write path that creates a tenant. Before it, a fleet went live by
someone hand-editing the database — so the behaviour worth pinning here is that
the three rows land together, scoped to the *new* fleet and not the founding
one, and that the owner can immediately sign in with the password the call
handed back.

Row-level security is a PostgreSQL feature the offline suite cannot exercise, so
the ``tenant_id`` assertions below are the load-bearing ones: they catch the
context-var mistake (writing the owner onto the founding tenant) even on SQLite.
The RLS ordering itself is covered by the marked PostgreSQL test.
"""
from __future__ import annotations

import re

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_TENANT_ID, bypass_tenant_scope
from app.modules.fleet.models import FleetUser
from app.modules.tenants.models import Tenant
from app.modules.users.models import User
from tests.conftest import verification_token

_ADMIN = {"X-Admin-Key": "test-admin-key"}

_PROVISION = {
    "name": "Acme Couriers",
    "slug": "acme-couriers",
    "owner_email": "kofi@acme.gh",
    "plan_tier": "growth",
    "courier_licence_ref": "GH-COURIER-4821",
    "insurance_ref": "INS-2026-6610",
}

_PASSWORD_SHAPE = re.compile(r"^[a-z2-9]{4}(-[a-z2-9]{4}){3}$")


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _provision(client: AsyncClient, **overrides) -> dict:
    response = await client.post(
        "/api/v1/admin/tenants",
        headers=_ADMIN,
        json={**_PROVISION, **overrides},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def test_provision_returns_the_fleet_and_a_one_time_password(
    client: AsyncClient, _admin_key: None
) -> None:
    body = await _provision(client)

    assert body["slug"] == "acme-couriers"
    assert body["name"] == "Acme Couriers"
    assert body["status"] == "trial"
    assert body["plan_tier"] == "growth"
    assert body["owner_email"] == "kofi@acme.gh"
    assert _PASSWORD_SHAPE.match(body["temporary_password"]), body[
        "temporary_password"
    ]
    assert "acme-couriers" in body["console_url_hint"]


async def test_owner_and_service_account_belong_to_the_new_tenant(
    client: AsyncClient,
    _admin_key: None,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The assertion that catches the context-var bug on SQLite.

    A provisioning path that forgets to rebind writes the owner onto the
    founding tenant — the request's own binding — and every check but this one
    still passes.
    """
    await _provision(client)

    async with sessionmaker() as session:
        with bypass_tenant_scope():
            tenant = (
                await session.execute(
                    select(Tenant).where(Tenant.slug == "acme-couriers")
                )
            ).scalar_one()
            owner = (
                await session.execute(
                    select(FleetUser).where(FleetUser.email == "kofi@acme.gh")
                )
            ).scalar_one()
            service_account = (
                await session.execute(
                    select(User).where(User.id == owner.user_id)
                )
            ).scalar_one()

    assert tenant.id != DEFAULT_TENANT_ID
    assert owner.tenant_id == tenant.id
    assert owner.role.value == "owner"
    assert service_account.tenant_id == tenant.id
    assert tenant.plan_id is not None


async def test_owner_can_sign_in_with_the_temporary_password(
    client: AsyncClient, _admin_key: None
) -> None:
    body = await _provision(client)

    signin = await client.post(
        "/api/v1/fleet/login",
        json={
            "email": "kofi@acme.gh",
            "password": body["temporary_password"],
            # The slug the console proxy carries from the subdomain.
            "fleet": body["slug"],
        },
    )
    assert signin.status_code == 200, signin.text
    payload = signin.json()
    assert payload["user"]["company"] == "Acme Couriers"
    # Provisioning does not confirm the address — the owner still has to open
    # the emailed link.
    assert payload["user"]["email_verified"] is False


async def test_owner_cannot_sign_in_without_naming_their_fleet(
    client: AsyncClient, _admin_key: None
) -> None:
    """No slug means the founding tenant, where this owner does not exist.

    Fails exactly like a wrong password — the caller learns nothing about which
    fleets are real.
    """
    body = await _provision(client)

    signin = await client.post(
        "/api/v1/fleet/login",
        json={"email": "kofi@acme.gh", "password": body["temporary_password"]},
    )
    assert signin.status_code == 401, signin.text


async def test_login_with_an_unknown_fleet_looks_like_a_bad_password(
    client: AsyncClient, _admin_key: None
) -> None:
    body = await _provision(client)

    signin = await client.post(
        "/api/v1/fleet/login",
        json={
            "email": "kofi@acme.gh",
            "password": body["temporary_password"],
            "fleet": "no-such-fleet",
        },
    )
    assert signin.status_code == 401, signin.text
    assert signin.json()["error"]["message"] == "Email or password is incorrect."


async def test_owner_gets_a_verification_link_they_can_spend(
    client: AsyncClient, _admin_key: None
) -> None:
    await _provision(client)

    confirmed = await client.post(
        "/api/v1/fleet/verify-email", json={"token": verification_token()}
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["email_verified"] is True


async def test_the_new_fleet_is_isolated_from_the_founding_one(
    client: AsyncClient, _admin_key: None
) -> None:
    """The owner's session sees their own empty fleet, not the seed data."""
    body = await _provision(client)
    signin = await client.post(
        "/api/v1/fleet/login",
        json={
            "email": "kofi@acme.gh",
            "password": body["temporary_password"],
            "fleet": body["slug"],
        },
    )
    token = signin.json()["access_token"]

    keys = await client.get(
        "/api/v1/fleet/keys", headers={"Authorization": f"Bearer {token}"}
    )
    assert keys.status_code == 200
    assert keys.json() == []


@pytest.mark.parametrize(
    "slug",
    ["Acme_Co", "-acme", "acme-", "a b", "ac", "acme.co", "aç"],
)
async def test_slug_must_be_a_dns_label(
    client: AsyncClient, _admin_key: None, slug: str
) -> None:
    response = await client.post(
        "/api/v1/admin/tenants",
        headers=_ADMIN,
        json={**_PROVISION, "slug": slug},
    )
    assert response.status_code == 422, response.text


@pytest.mark.parametrize("slug", ["www", "admin", "api", "track", "okadadrop"])
async def test_reserved_slugs_are_refused(
    client: AsyncClient, _admin_key: None, slug: str
) -> None:
    response = await client.post(
        "/api/v1/admin/tenants",
        headers=_ADMIN,
        json={**_PROVISION, "slug": slug},
    )
    assert response.status_code == 422, response.text


async def test_duplicate_slug_conflicts(
    client: AsyncClient, _admin_key: None
) -> None:
    await _provision(client)
    again = await client.post(
        "/api/v1/admin/tenants",
        headers=_ADMIN,
        json={**_PROVISION, "owner_email": "other@acme.gh"},
    )
    assert again.status_code == 409, again.text


async def test_unknown_plan_tier_is_rejected(
    client: AsyncClient, _admin_key: None
) -> None:
    response = await client.post(
        "/api/v1/admin/tenants",
        headers=_ADMIN,
        json={**_PROVISION, "plan_tier": "enterprise"},
    )
    assert response.status_code == 422, response.text


async def test_provisioning_requires_the_admin_key(client: AsyncClient) -> None:
    response = await client.post("/api/v1/admin/tenants", json=_PROVISION)
    assert response.status_code == 403, response.text
