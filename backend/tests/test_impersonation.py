"""Us looking at a fleet's data — the one path that crosses tenants on purpose.

Slice 3 bound the ``X-Admin-Key`` surface to the founding tenant, which is right
for a single-fleet deployment and useless the moment there are two: every
support question would be answered about the wrong company.

This is how it crosses over, and the shape is the whole point. **The header is
not the authority.** ``X-Tenant`` names a fleet; the row in
``impersonation_sessions`` decides whether this key may currently read it. So
there is no path that reads another fleet's data without first writing down who
is doing it and why — the audit row is what authorises the switch, not a record
kept afterwards out of politeness.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
from app.modules.enums import UserRole
from app.modules.tenants.impersonation import ImpersonationSession
from app.modules.users.models import User

ADMIN = {"X-Admin-Key": "test-admin-key"}
_REASON = "Customer ticket 4412 — their board shows no riders."


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    get_settings.cache_clear()
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    yield
    get_settings.cache_clear()


async def _customer_on(
    sessionmaker: async_sessionmaker[AsyncSession],
    tenant_id: uuid.UUID,
    *,
    phone: str,
    name: str,
) -> uuid.UUID:
    token = current_tenant_id.set(tenant_id)
    try:
        async with sessionmaker() as session:
            user = User(phone=phone, name=name, role=UserRole.SENDER)
            session.add(user)
            await session.commit()
            return user.id
    finally:
        current_tenant_id.reset(token)


pytestmark = pytest.mark.usefixtures("_admin_key")


async def test_the_header_alone_changes_nothing(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> None:
    """The test this file exists for.

    If ``X-Tenant`` were honoured on its own, anyone holding the shared admin
    key could read every fleet in the system with no record of having done it —
    which is precisely the back door the audit table is supposed to prevent.
    """
    await _a_customer_in_each_fleet(sessionmaker, rival_tenant)

    listed = await client.get(
        "/api/v1/admin/users",
        headers={**ADMIN, "X-Tenant": str(rival_tenant)},
    )
    assert listed.status_code == 200, listed.text
    names = {u["name"] for u in listed.json()["items"]}
    assert names == {"Founding Customer"}, "no live switch, so no crossing over"


async def test_a_reason_is_required(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    """Free text, not a dropdown. "Why were you in this fleet's data on the
    4th?" should have an answer written before the question was asked."""
    for body in ({}, {"reason": ""}, {"reason": "looking"}):
        refused = await client.post(
            f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
            json=body,
            headers=ADMIN,
        )
        assert refused.status_code == 422, refused.text


async def test_a_live_switch_lets_the_header_through_and_is_written_down(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> None:
    await _a_customer_in_each_fleet(sessionmaker, rival_tenant)

    started = await client.post(
        f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    assert started.status_code == 201, started.text
    assert started.json()["reason"] == _REASON
    assert started.json()["ended_at"] is None

    listed = await client.get(
        "/api/v1/admin/users",
        headers={**ADMIN, "X-Tenant": str(rival_tenant)},
    )
    names = {u["name"] for u in listed.json()["items"]}
    assert names == {"Rival Customer"}

    # And without the header the same key is back where it started.
    default = await client.get("/api/v1/admin/users", headers=ADMIN)
    assert {u["name"] for u in default.json()["items"]} == {"Founding Customer"}

    async with sessionmaker() as session:
        row = (await session.execute(select(ImpersonationSession))).scalar_one()
    assert row.tenant_id == rival_tenant
    assert row.reason == _REASON
    assert row.actor != "test-admin-key", "the key itself is never the audit actor"


async def test_a_switch_expires_on_its_own(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> None:
    """Nobody is left holding another company's data because they closed a tab."""
    await _a_customer_in_each_fleet(sessionmaker, rival_tenant)
    await client.post(
        f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    async with sessionmaker() as session:
        row = (await session.execute(select(ImpersonationSession))).scalar_one()
        row.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()

    listed = await client.get(
        "/api/v1/admin/users",
        headers={**ADMIN, "X-Tenant": str(rival_tenant)},
    )
    assert {u["name"] for u in listed.json()["items"]} == {"Founding Customer"}


async def test_ending_it_early_takes_effect_immediately(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    rival_tenant: uuid.UUID,
) -> None:
    await _a_customer_in_each_fleet(sessionmaker, rival_tenant)
    await client.post(
        f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    ended = await client.delete("/api/v1/admin/impersonate", headers=ADMIN)
    assert ended.status_code == 204, ended.text

    listed = await client.get(
        "/api/v1/admin/users",
        headers={**ADMIN, "X-Tenant": str(rival_tenant)},
    )
    assert {u["name"] for u in listed.json()["items"]} == {"Founding Customer"}


async def test_a_fleet_can_read_who_looked_at_their_data(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    """The difference between a support tool and a back door."""
    await client.post(
        f"/api/v1/admin/tenants/{DEFAULT_TENANT_ID}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    console = await client.post(
        "/api/v1/fleet/register",
        json={
            "email": "owner@acme.gh",
            "password": "hunter2hunter2",
            "company": "Acme Couriers",
        },
    )
    headers = {"Authorization": f"Bearer {console.json()['access_token']}"}

    visits = await client.get("/api/v1/fleet/impersonations", headers=headers)
    assert visits.status_code == 200, visits.text
    assert [v["reason"] for v in visits.json()] == [_REASON]


async def test_impersonating_a_fleet_that_does_not_exist_is_a_404(
    client: AsyncClient
) -> None:
    refused = await client.post(
        f"/api/v1/admin/tenants/{uuid.uuid4()}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    assert refused.status_code == 404, refused.text


async def _a_customer_in_each_fleet(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    await _customer_on(
        sessionmaker, DEFAULT_TENANT_ID, phone="+233201110001", name="Founding Customer"
    )
    await _customer_on(
        sessionmaker, rival_tenant, phone="+233201110002", name="Rival Customer"
    )


# -- the switcher's own list ------------------------------------------------


async def test_the_console_can_list_the_fleets_it_may_switch_into(
    client: AsyncClient, rival_tenant: uuid.UUID, _admin_key: None
) -> None:
    """A switcher with no list is not a switcher.

    Impersonation could be started for a tenant id since Slice 5 and nothing
    listed them, so our own console could only switch between fleets if you
    already knew a UUID. This is the one cross-tenant read with no session
    behind it — you cannot ask somebody to switch before showing them what
    there is to switch into — and it is thin for exactly that reason.
    """
    listed = await client.get("/api/v1/admin/tenants", headers=ADMIN)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    slugs = {row["slug"] for row in body}
    assert {"okadadrop", "rival"} <= slugs

    # Identity only. Nothing about the fleet's operation rides on this.
    assert set(body[0]) == {
        "id",
        "slug",
        "name",
        "status",
        "billing_mode",
        "created_at",
        "impersonating",
    }


async def test_the_list_says_which_fleet_we_are_currently_inside(
    client: AsyncClient, rival_tenant: uuid.UUID, _admin_key: None
) -> None:
    """The console shows this on a banner, and the banner is the whole
    difference between a support tool and a back door — so the flag comes from
    the same live rows that authorise the switch, not from what the browser
    thinks it clicked."""
    before = (await client.get("/api/v1/admin/tenants", headers=ADMIN)).json()
    assert not any(row["impersonating"] for row in before)

    started = await client.post(
        f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    assert started.status_code == 201, started.text

    during = (await client.get("/api/v1/admin/tenants", headers=ADMIN)).json()
    inside = [row["slug"] for row in during if row["impersonating"]]
    assert inside == ["rival"]

    await client.delete("/api/v1/admin/impersonate", headers=ADMIN)
    after = (await client.get("/api/v1/admin/tenants", headers=ADMIN)).json()
    assert not any(row["impersonating"] for row in after)


async def test_listing_fleets_needs_the_admin_key(client: AsyncClient) -> None:
    refused = await client.get("/api/v1/admin/tenants")
    assert refused.status_code in (401, 403), refused.text


async def test_the_list_can_be_searched(
    client: AsyncClient, rival_tenant: uuid.UUID, _admin_key: None
) -> None:
    found = await client.get(
        "/api/v1/admin/tenants", params={"q": "riv"}, headers=ADMIN
    )
    assert [row["slug"] for row in found.json()] == ["rival"]


async def test_recording_a_payment_needs_the_switch(
    client: AsyncClient,
    rival_tenant: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
    _admin_key: None,
) -> None:
    """The money path crosses tenants like everything else, and is not special.

    Recording a transfer is the manual half of how we get paid (§3.3) — the
    thing that lets us invoice a Ghanaian fleet with no local entity and no card
    their bank keeps re-blocking. It is also a write against another company's
    books, so it goes through the same door: without a live session the header
    does nothing and the invoice is **not found**, which is exactly what a
    made-up id returns. Nothing distinguishes "no such invoice" from "an invoice
    you may not touch", because the difference is itself information.
    """
    from datetime import date

    from app.modules.billing.service import BillingService, Period
    from app.modules.enums import BillingMode
    from app.modules.tenants.models import Plan, Tenant

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            tenant = await session.get(Tenant, rival_tenant)
            tenant.billing_mode = BillingMode.DIRECT
            plan = (await session.execute(select(Plan))).scalars().first()
            tenant.plan_id = plan.id
            await session.commit()
        async with sessionmaker() as session:
            async with session.begin():
                billing = BillingService(session)
                draft = await billing.draft_for_period(
                    Period(start=date(2026, 6, 1), end=date(2026, 8, 31))
                )
                issued = await billing.issue(draft)
                invoice_id = issued.id
    finally:
        current_tenant_id.reset(token)

    path = f"/api/v1/admin/billing/invoices/{invoice_id}/payments"
    body = {"amount_minor": 1000}

    blind = await client.post(path, json=body, headers=ADMIN)
    assert blind.status_code == 404, blind.text

    # The header alone is not the authority — the audit row is.
    headed = await client.post(
        path, json=body, headers={**ADMIN, "X-Tenant": str(rival_tenant)}
    )
    assert headed.status_code == 404, headed.text

    started = await client.post(
        f"/api/v1/admin/tenants/{rival_tenant}/impersonate",
        json={"reason": _REASON},
        headers=ADMIN,
    )
    assert started.status_code == 201, started.text

    allowed = await client.post(
        path, json=body, headers={**ADMIN, "X-Tenant": str(rival_tenant)}
    )
    assert allowed.status_code == 201, allowed.text
