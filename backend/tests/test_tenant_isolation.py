"""Two fleets in one database, proving they cannot see each other.

This is the file that has to be right. Everything else in the pivot is
recoverable; a cross-tenant leak between two competing Ghanaian fleets is not.

What it exercises is **layer one** — the application filter in
``app.core.tenancy``. The suite runs on SQLite, which has neither GUCs nor
row-level security, so the database guarantee cannot be tested here at all.
``test_rls_postgres.py`` covers that against real PostgreSQL, and the split is
deliberate: the layer tested here is the convenient one, and convenient is a
synonym for easy to get subtly wrong.

Reads of another fleet's row must answer **404, not 403**. A 403 confirms the
row exists, which for a rival fleet's delivery is itself the leak.
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.tenancy import (
    DEFAULT_TENANT_ID,
    TenantContextMissing,
    active_tenant_id,
    bypass_tenant_scope,
    current_tenant_id,
    require_tenant_id,
    tenant_key,
)
from app.modules.users.models import User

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
    "payment_method": "cash",
}


# -- the headline: one fleet's job is invisible to another -----------------


async def test_a_rival_cannot_read_our_delivery(
    client: AsyncClient, auth_headers: dict[str, str], rival_headers: dict[str, str]
) -> None:
    booked = await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    assert booked.status_code == 201, booked.text
    delivery_id = booked.json()["id"]

    # 404 and not 403: a rival learning that this id *exists* has already
    # learned that we have a customer at that address.
    seen = await client.get(f"/api/v1/deliveries/{delivery_id}", headers=rival_headers)
    assert seen.status_code == 404, seen.text


async def test_a_rivals_list_is_empty_of_our_jobs(
    client: AsyncClient, auth_headers: dict[str, str], rival_headers: dict[str, str]
) -> None:
    await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    listed = await client.get("/api/v1/deliveries", headers=rival_headers)
    assert listed.status_code == 200, listed.text
    assert listed.json() == []


async def test_a_rival_cannot_cancel_our_delivery(
    client: AsyncClient, auth_headers: dict[str, str], rival_headers: dict[str, str]
) -> None:
    """Writes are scoped too, not just reads.

    A filter applied only to SELECTs would leave an UPDATE addressed by primary
    key reaching straight through it.
    """
    booked = await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    delivery_id = booked.json()["id"]
    cancelled = await client.post(
        f"/api/v1/deliveries/{delivery_id}/cancel", headers=rival_headers
    )
    assert cancelled.status_code == 404, cancelled.text

    # And ours is untouched.
    ours = await client.get(f"/api/v1/deliveries/{delivery_id}", headers=auth_headers)
    assert ours.json()["status"] == "pending"


async def test_our_own_delivery_is_still_readable(
    client: AsyncClient, auth_headers: dict[str, str], rival_headers: dict[str, str]
) -> None:
    """The control. A filter that hides everything from everyone also passes
    every test above."""
    booked = await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    delivery_id = booked.json()["id"]
    ours = await client.get(f"/api/v1/deliveries/{delivery_id}", headers=auth_headers)
    assert ours.status_code == 200, ours.text
    assert ours.json()["id"] == delivery_id


async def test_a_rivals_profile_is_not_ours(
    client: AsyncClient, auth_headers: dict[str, str], rival_headers: dict[str, str]
) -> None:
    mine = await client.get("/api/v1/users/me", headers=auth_headers)
    theirs = await client.get("/api/v1/users/me", headers=rival_headers)
    assert mine.status_code == theirs.status_code == 200
    assert mine.json()["id"] != theirs.json()["id"]


# -- the ORM filter itself -------------------------------------------------


async def test_a_query_sees_only_the_bound_tenants_rows(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    from sqlalchemy import select

    async with sessionmaker() as session:
        session.add(User(phone="+233240000801", name="Ours"))
        await session.commit()

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            session.add(User(phone="+233240000802", name="Theirs"))
            await session.commit()
            names = (await session.execute(select(User.name))).scalars().all()
        assert "Theirs" in names and "Ours" not in names
    finally:
        current_tenant_id.reset(token)

    async with sessionmaker() as session:
        names = (await session.execute(select(User.name))).scalars().all()
    assert "Ours" in names and "Theirs" not in names


async def test_get_by_primary_key_is_scoped_too(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    """Addressing a row directly must not be a way around the filter.

    This is the shape of the bug the filter exists to prevent: an id arrives
    from a URL, a repository looks it up by primary key, and nothing in that
    path mentions a tenant.
    """
    from sqlalchemy import select

    async with sessionmaker() as session:
        ours = User(phone="+233240000803", name="Ours")
        session.add(ours)
        await session.commit()
        ours_id = ours.id

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            found = (
                await session.execute(select(User).where(User.id == ours_id))
            ).scalar_one_or_none()
        assert found is None
    finally:
        current_tenant_id.reset(token)


async def test_bypass_is_bounded_by_its_block(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    from sqlalchemy import func, select

    async with sessionmaker() as session:
        session.add(User(phone="+233240000804", name="Ours"))
        await session.commit()
    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            session.add(User(phone="+233240000805", name="Theirs"))
            await session.commit()
    finally:
        current_tenant_id.reset(token)

    async with sessionmaker() as session:
        scoped = await session.scalar(select(func.count()).select_from(User))
        with bypass_tenant_scope():
            everyone = await session.scalar(select(func.count()).select_from(User))
        after = await session.scalar(select(func.count()).select_from(User))

    assert everyone > scoped, "bypass did not widen the query"
    assert after == scoped, "bypass leaked past the end of its block"


# -- Redis: the half row-level security cannot reach (D1) ------------------


def test_redis_keys_are_namespaced_by_fleet(rival_tenant: uuid.UUID) -> None:
    ours = tenant_key("riders:geo")
    token = current_tenant_id.set(rival_tenant)
    try:
        theirs = tenant_key("riders:geo")
    finally:
        current_tenant_id.reset(token)
    assert ours != theirs
    assert str(DEFAULT_TENANT_ID) in ours and str(rival_tenant) in theirs


async def test_one_fleets_rider_positions_are_invisible_to_another(
    fake_redis: object, rival_tenant: uuid.UUID
) -> None:
    """Written through the store, read through the store, as another fleet.

    A shared GEO index would mean a search for a job in one fleet returning
    another fleet's riders — the most direct leak in the system, and one
    PostgreSQL policies cannot see because none of it is in PostgreSQL.
    """
    from app.modules.riders.location_store import RiderLocationStore

    rider_id = uuid.uuid4()
    ours = RiderLocationStore(fake_redis, presence_ttl_s=60, available_ttl_s=600)
    await ours.heartbeat(rider_id, 5.556, -0.182)
    assert await ours.is_online(rider_id) is True

    token = current_tenant_id.set(rival_tenant)
    try:
        theirs = RiderLocationStore(fake_redis, presence_ttl_s=60, available_ttl_s=600)
        assert await theirs.is_online(rider_id) is False
        assert await theirs.position(rider_id) is None
    finally:
        current_tenant_id.reset(token)


async def test_an_offer_cannot_be_claimed_from_another_fleet(
    fake_redis: object, rival_tenant: uuid.UUID
) -> None:
    from app.modules.dispatch.offer_store import OfferStore

    delivery_id, rider_id = uuid.uuid4(), uuid.uuid4()
    ours = OfferStore(fake_redis, state_ttl_s=300)
    await ours.create_offer(delivery_id, rider_id, ttl_s=60, event={"type": "offer"})
    assert await ours.get_offer(delivery_id) == rider_id

    token = current_tenant_id.set(rival_tenant)
    try:
        theirs = OfferStore(fake_redis, state_ttl_s=300)
        assert await theirs.get_offer(delivery_id) is None
        assert await theirs.claim_offer(delivery_id, rider_id) is False
    finally:
        current_tenant_id.reset(token)
    # Ours is untouched by the rival's attempt to claim it.
    assert await ours.get_offer(delivery_id) == rider_id


# -- background work must never guess (D2) --------------------------------


def test_a_task_without_a_tenant_raises_rather_than_no_ops() -> None:
    """The whole point of ``require_tenant_id``.

    With row-level security on and no tenant bound, a task's queries match
    nothing and it returns successfully having done no work. A sweep that stops
    sweeping while reporting success is discovered months later by a customer;
    a task that raises is discovered by the next alert.
    """
    assert current_tenant_id.get() is None
    with pytest.raises(TenantContextMissing):
        require_tenant_id()


def test_the_lenient_accessor_still_has_a_default() -> None:
    """Request paths keep the founding-tenant fallback; only tasks are strict."""
    assert active_tenant_id() == DEFAULT_TENANT_ID


# -- signed quotes are fleet-bound (D6) -----------------------------------


async def test_a_quote_from_one_fleet_is_refused_by_another(
    rival_tenant: uuid.UUID,
) -> None:
    """Rate cards are per fleet, so a quote token has to name its fleet.

    Without it the signature proves the *price* was not edited while saying
    nothing about whose price it was — and a token minted against a cheap
    fleet's card would book at that price against an expensive one.
    """
    from datetime import UTC, datetime, timedelta

    from app.modules.pricing.quote_lock import QuoteLockError, decode_quote, encode_quote
    from app.modules.pricing.schemas import FareBreakdown

    fare = FareBreakdown(
        base_fare=10.0, distance_km=6.2, distance_fee=12.0,
        service_fee=2.0, total_fare=24.5,
    )
    now = datetime.now(UTC)
    token = encode_quote(
        fare, quote_id="q1", issued_at=now,
        expires_at=now + timedelta(minutes=15), secret="s",
    )
    assert decode_quote(token, distance_km=6.2, secret="s").total_fare == 24.5

    ctx = current_tenant_id.set(rival_tenant)
    try:
        with pytest.raises(QuoteLockError):
            decode_quote(token, distance_km=6.2, secret="s")
    finally:
        current_tenant_id.reset(ctx)


# -- the live tracking socket ---------------------------------------------




# -- signing in to the right fleet ----------------------------------------
#
# A phone number is unique per tenant, not globally, so it no longer identifies
# an account on its own. The rider names their fleet with a code their fleet
# gave them, and that code resolves the tenant *before* the first query — which
# is what lets `users` stay behind a row-level-security policy rather than
# needing a privileged cross-tenant read at the front door.


async def test_the_same_phone_signs_into_two_different_accounts(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    """The case the whole design exists for: one rider, two fleets."""
    from tests.conftest import DEV_CODE

    shared = "+233240555001"

    founding = await client.post(
        "/api/v1/auth/otp/request", json={"phone": shared}
    )
    assert founding.status_code == 202, founding.text
    a = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": shared, "code": DEV_CODE}
    )
    assert a.status_code == 200, a.text

    await client.post(
        "/api/v1/auth/otp/request", json={"phone": shared, "fleet": "rival"}
    )
    b = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": shared, "code": DEV_CODE, "fleet": "rival"},
    )
    assert b.status_code == 200, b.text

    assert a.json()["user"]["id"] != b.json()["user"]["id"], (
        "the same phone at two fleets must be two accounts"
    )


async def test_a_fleet_code_only_reaches_its_own_fleets_account(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    from tests.conftest import DEV_CODE

    shared = "+233240555002"
    mine = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": shared, "code": DEV_CODE}
    )
    my_id = mine.json()["user"]["id"]

    theirs = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": shared, "code": DEV_CODE, "fleet": "rival"},
    )
    # Signing in at the rival fleet creates *their* account, and cannot reach
    # the one at the founding fleet.
    assert theirs.json()["user"]["id"] != my_id


async def test_an_unknown_fleet_code_is_refused(client: AsyncClient) -> None:
    """And refused the same way a wrong code is.

    A tenant slug is also a console subdomain, so a caller able to tell "no such
    fleet" from "wrong code" could enumerate the entire customer list by
    watching which slugs answer differently.
    """
    from tests.conftest import DEV_CODE

    response = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": "+233240555003", "code": DEV_CODE, "fleet": "not-a-fleet"},
    )
    assert response.status_code == 401, response.text


async def test_omitting_the_fleet_code_still_works(client: AsyncClient) -> None:
    """Single-fleet deployments, and every app build already in the field."""
    from app.core.tenancy import DEFAULT_TENANT_ID
    from tests.conftest import DEV_CODE

    requested = await client.post(
        "/api/v1/auth/otp/request", json={"phone": "+233240555004"}
    )
    assert requested.status_code == 202
    verified = await client.post(
        "/api/v1/auth/otp/verify", json={"phone": "+233240555004", "code": DEV_CODE}
    )
    assert verified.status_code == 200, verified.text
    # Asserted on the token rather than the profile: `tenant_id` is internal and
    # deliberately absent from UserRead, and the claim is what actually decides
    # which fleet every later request reads.
    from app.core.config import get_settings
    from app.core.security import decode_token_claims

    claims = decode_token_claims(verified.json()["access_token"], get_settings())
    assert claims.tenant_id == DEFAULT_TENANT_ID


async def test_a_fleet_gets_exactly_one_settings_row(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """UNIQUE (tenant_id) on tenant_settings, and why it matters.

    The repository reads settings with LIMIT 1 scoped to the tenant. Two rows
    for one fleet would mean an arbitrary rate card — one price on one request,
    another on the next, nothing erroring. Wrong money, discovered by a
    customer (risk D7).
    """
    from sqlalchemy.exc import IntegrityError

    from app.modules.tenant_settings.models import TenantSettings

    async with sessionmaker() as session:
        session.add(TenantSettings())
        await session.commit()
    with pytest.raises(IntegrityError):
        async with sessionmaker() as session:
            session.add(TenantSettings())
            await session.commit()


# -- the console API -------------------------------------------------------
#
# The console reuses the services the admin dashboard has always used. Those
# services never mention a tenant, which is exactly why they need testing here:
# their correctness now rests entirely on the filter, and a regression in it
# would show up as one fleet reading another's board rather than as an error.


async def _console_session(client: AsyncClient, email: str) -> dict[str, str]:
    response = await client.post(
        "/api/v1/fleet/register",
        json={"email": email, "password": "hunter2hunter2", "company": "A Fleet"},
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_a_consoles_job_list_holds_only_its_own_fleets_work(
    client: AsyncClient,
    auth_headers: dict[str, str],
    rival_tenant: uuid.UUID,
) -> None:
    booked = await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    assert booked.status_code == 201, booked.text

    ours = await _console_session(client, "owner@founding.gh")
    listed = await client.get("/api/v1/fleet/jobs", headers=ours)
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@rival.gh")
    finally:
        current_tenant_id.reset(token)

    theirs = await client.get("/api/v1/fleet/jobs", headers=rival)
    assert theirs.status_code == 200, theirs.text
    assert theirs.json()["total"] == 0, "a rival console must see none of our work"


async def test_a_console_cannot_open_another_fleets_job(
    client: AsyncClient, auth_headers: dict[str, str], rival_tenant: uuid.UUID
) -> None:
    booked = await client.post("/api/v1/deliveries", json=_BOOKING, headers=auth_headers)
    job_id = booked.json()["id"]

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@rival2.gh")
    finally:
        current_tenant_id.reset(token)

    # 404, not 403: the row is gone before authorisation is even considered,
    # and confirming it exists would itself be the leak.
    seen = await client.get(f"/api/v1/fleet/jobs/{job_id}", headers=rival)
    assert seen.status_code == 404, seen.text


async def test_each_console_reads_its_own_settings(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    """The rate card is per fleet, and getting this wrong is wrong money."""
    ours = await _console_session(client, "owner@a.gh")
    changed = await client.patch(
        "/api/v1/fleet/settings", json={"pricing_base_fare": 99.0}, headers=ours
    )
    assert changed.status_code == 200, changed.text

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@b.gh")
    finally:
        current_tenant_id.reset(token)

    theirs = await client.get("/api/v1/fleet/settings", headers=rival)
    assert theirs.status_code == 200, theirs.text
    assert theirs.json()["pricing_base_fare"] != 99.0


async def test_a_rival_console_cannot_act_on_our_job(
    client: AsyncClient,
    auth_headers: dict[str, str],
    rival_tenant: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Reading is not the only way to reach across.

    Assign, unassign, redispatch and cancel all change a job; a console that
    could drive them on someone else's work would be worse than one that could
    merely read it. All four answer 404, not 403 — confirming the job exists is
    itself the leak, and a rival who learns a delivery id is real has learned
    something.
    """
    booked = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    job_id = booked.json()["id"]

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@rival.gh")
    finally:
        current_tenant_id.reset(token)

    for action in ("unassign", "redispatch", "cancel"):
        refused = await client.post(
            f"/api/v1/fleet/jobs/{job_id}/{action}", headers=rival
        )
        assert refused.status_code == 404, (action, refused.text)

    assigned = await client.post(
        f"/api/v1/fleet/jobs/{job_id}/assign",
        json={"rider_id": str(uuid.uuid4())},
        headers=rival,
    )
    assert assigned.status_code == 404, assigned.text


async def test_a_rival_board_shows_none_of_our_riders_or_jobs(
    client: AsyncClient,
    auth_headers: dict[str, str],
    rival_tenant: uuid.UUID,
    fake_redis,
) -> None:
    """The board joins Redis to Postgres, and only one of those two is behind a
    row-level-security policy. The join is where a mistake would surface."""
    from app.core.config import get_settings
    from app.modules.riders.location_store import RiderLocationStore

    booked = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    assert booked.status_code == 201, booked.text

    settings = get_settings()

    def store() -> RiderLocationStore:
        return RiderLocationStore(
            fake_redis,
            presence_ttl_s=settings.rider_presence_ttl_s,
            available_ttl_s=settings.rider_available_ttl_s,
        )

    ours = await _console_session(client, "owner@founding.gh")
    our_rider = uuid.uuid4()
    await store().heartbeat(our_rider, 5.5560, -0.1820)

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@rival.gh")
        await store().heartbeat(uuid.uuid4(), 5.5560, -0.1820)
    finally:
        current_tenant_id.reset(token)

    mine = (await client.get("/api/v1/fleet/board", headers=ours)).json()
    assert len(mine["jobs"]) == 1
    assert [r["user_id"] for r in mine["riders"]] == [str(our_rider)]

    theirs = (await client.get("/api/v1/fleet/board", headers=rival)).json()
    assert theirs["jobs"] == []
    assert our_rider not in {uuid.UUID(r["user_id"]) for r in theirs["riders"]}


async def test_a_rival_console_reads_none_of_our_earnings_or_people(
    client: AsyncClient,
    auth_headers: dict[str, str],
    rival_tenant: uuid.UUID,
) -> None:
    ours = await _console_session(client, "owner@founding.gh")
    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await _console_session(client, "owner@rival.gh")
    finally:
        current_tenant_id.reset(token)

    today = date.today()
    report = await client.get(
        "/api/v1/fleet/riders/earnings",
        params={"from": str(today - timedelta(days=7)), "to": str(today)},
        headers=rival,
    )
    assert report.status_code == 200, report.text
    assert report.json()["riders"] == [], "no riders of ours in their report"

    mine = (await client.get("/api/v1/fleet/members", headers=ours)).json()
    theirs = (await client.get("/api/v1/fleet/members", headers=rival)).json()
    assert {m["email"] for m in mine} == {"owner@founding.gh"}
    assert {m["email"] for m in theirs} == {"owner@rival.gh"}

    # And one console cannot remove the other's people.
    refused = await client.delete(
        f"/api/v1/fleet/members/{mine[0]['id']}", headers=rival
    )
    assert refused.status_code == 404, refused.text


# -- public branding -------------------------------------------------------


async def test_public_branding_needs_no_session(client: AsyncClient) -> None:
    """A console sign-in page and a tracking link both wear a fleet's colours
    before anyone has authenticated."""
    response = await client.get("/api/v1/public/tenants/okadadrop/branding")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["slug"] == "okadadrop"
    assert body["display_name"]


async def test_public_branding_says_nothing_operational(client: AsyncClient) -> None:
    """Anyone who can guess a slug can read this, and a slug is a subdomain."""
    body = (await client.get("/api/v1/public/tenants/okadadrop/branding")).json()
    assert set(body) == {
        "slug",
        "display_name",
        "logo_url",
        "primary_color",
        "support_phone",
    }


async def test_an_unknown_fleet_is_a_plain_404(client: AsyncClient) -> None:
    """"No such fleet" and "that fleet told us nothing" must read the same, or
    the endpoint enumerates the customer list."""
    response = await client.get("/api/v1/public/tenants/not-a-fleet/branding")
    assert response.status_code == 404


async def test_branding_set_in_the_console_is_what_the_public_sees(
    client: AsyncClient,
) -> None:
    session = await _console_session(client, "owner@brand.gh")
    saved = await client.put(
        "/api/v1/fleet/branding",
        json={"app_display_name": "Acme Couriers", "primary_color": "#123456"},
        headers=session,
    )
    assert saved.status_code == 200, saved.text

    public = (await client.get("/api/v1/public/tenants/okadadrop/branding")).json()
    assert public["display_name"] == "Acme Couriers"
    assert public["primary_color"] == "#123456"


async def test_a_colour_that_is_not_a_colour_is_refused(
    client: AsyncClient,
) -> None:
    """It is interpolated into a stylesheet the console serves, so a value that
    is not a colour is a value that can close a declaration and open something
    else."""
    session = await _console_session(client, "owner@css.gh")
    response = await client.put(
        "/api/v1/fleet/branding",
        json={"primary_color": "red; } body { display: none"},
        headers=session,
    )
    assert response.status_code == 422


# -- addresses --------------------------------------------------------------


async def test_the_console_looks_addresses_up_as_its_own_fleet(
    client: AsyncClient,
    rival_tenant: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The reason ``/fleet/places`` exists at all.

    ``/places/autocomplete`` is unauthenticated, which is right for the rider
    and sender apps and wrong for a console: no session means no tenant, so
    every lookup resolves under the founding fleet. Slice 6's cascade consults
    the caller's own address book first and writes its geocode cache per
    tenant — so a console booking through the public route would be suggested
    another fleet's addresses and would spend its lookups filling that fleet's
    cache.

    Nothing here is new behaviour. The whole difference is that the request
    carries a tenant, and this is the test that says so.
    """
    from app.core.config import get_settings
    from app.modules.enums import UserRole
    from app.modules.places.models import SavedPlace
    from app.modules.tenant_settings.repository import TenantSettingsRepository

    settings = get_settings()

    async def address_book(tenant_id: uuid.UUID, label: str, phone: str) -> None:
        """One saved place on one fleet, with the free cascade switched on so
        the address-book step actually runs."""
        token = current_tenant_id.set(tenant_id)
        try:
            async with sessionmaker() as session:
                row = await TenantSettingsRepository(session).get_or_create(settings)
                row.maps_live = True
                user = User(phone=phone, name="Dispatcher", role=UserRole.SENDER)
                session.add(user)
                await session.flush()
                session.add(
                    SavedPlace(
                        user_id=user.id,
                        label=label,
                        address=f"{label}, Accra",
                        lat=5.6,
                        lng=-0.19,
                    )
                )
                await session.commit()
        finally:
            current_tenant_id.reset(token)

    await address_book(DEFAULT_TENANT_ID, "Ours Pharmacy", "+233201230001")
    await address_book(rival_tenant, "Rivals Depot", "+233201230002")

    ours = await _console_session(client, "owner@places.gh")
    token = current_tenant_id.set(rival_tenant)
    try:
        theirs = await _console_session(client, "owner@rivalplaces.gh")
    finally:
        current_tenant_id.reset(token)

    def titles(response) -> set[str]:
        assert response.status_code == 200, response.text
        return {row["title"] for row in response.json()}

    # One query that matches *both* fleets' saved places — every address here
    # ends ", Accra". The cascade short-circuits on the address book when it
    # finds anything, so each side answers from its own book and neither
    # reaches a provider; what each one is missing is therefore a fact about
    # tenancy, not about a lookup that failed.
    mine = titles(
        await client.get(
            "/api/v1/fleet/places/autocomplete",
            params={"q": "Accra"},
            headers=ours,
        )
    )
    theirs_seen = titles(
        await client.get(
            "/api/v1/fleet/places/autocomplete",
            params={"q": "Accra"},
            headers=theirs,
        )
    )

    assert mine == {"Ours Pharmacy"}, (
        "one fleet's console must not be suggested another fleet's addresses"
    )
    # Asserted from both sides, so the line above cannot pass merely because
    # the address-book step never ran at all.
    assert theirs_seen == {"Rivals Depot"}


async def test_address_lookup_needs_a_session(client: AsyncClient) -> None:
    """Not merely tidiness: an unauthenticated call is an untenanted one, and
    the cascade would answer it out of — and cache it into — the founding
    fleet."""
    for path, params in (
        ("autocomplete", {"q": "Osu"}),
        ("resolve", {"place_id": "osm:node:1"}),
    ):
        refused = await client.get(f"/api/v1/fleet/places/{path}", params=params)
        assert refused.status_code == 401, (path, refused.text)


# -- branded tracking -------------------------------------------------------


async def test_a_tracking_link_wears_its_own_fleets_brand(
    client: AsyncClient,
    auth_headers: dict[str, str],
    rival_tenant: uuid.UUID,
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The page a recipient opens is the fleet's, not ours and not a rival's.

    The tracking route is the one place that legitimately reads across tenants —
    it resolves the fleet from the delivery row, because the id in the path is
    the entire credential. That makes it the one place where getting the tenant
    wrong would put one fleet's name and colours on another fleet's delivery, in
    front of a member of the public. So the branding it returns is asserted from
    both sides.
    """
    from app.modules.tenants.models import Tenant

    async def brand(tenant_id: uuid.UUID, name: str, colour: str) -> None:
        token = current_tenant_id.set(tenant_id)
        try:
            async with sessionmaker() as session:
                tenant = await session.get(Tenant, tenant_id)
                tenant.app_display_name = name
                tenant.primary_color = colour
                await session.commit()
        finally:
            current_tenant_id.reset(token)

    await brand(DEFAULT_TENANT_ID, "Acme Couriers", "#7c3aed")
    await brand(rival_tenant, "Beta Logistics", "#b91c1c")

    ours = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    assert ours.status_code == 201, ours.text
    job_id = ours.json()["id"]

    tracked = await client.get(f"/api/v1/track/{job_id}/public")
    assert tracked.status_code == 200, tracked.text
    fleet = tracked.json()["fleet"]
    assert fleet["display_name"] == "Acme Couriers"
    assert fleet["primary_color"] == "#7c3aed"
    assert fleet["display_name"] != "Beta Logistics"


async def test_tracking_branding_needs_no_session(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    """A recipient has no account and never will.

    Worth its own assertion because the console's gate now redirects anything
    without a session to a sign-in form, and doing that to somebody waiting for
    a parcel would be the worst possible version of this feature.
    """
    booked = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    job_id = booked.json()["id"]
    # No Authorization header at all.
    tracked = await client.get(f"/api/v1/track/{job_id}/public")
    assert tracked.status_code == 200, tracked.text
    assert tracked.json()["fleet"]["display_name"]


def test_cors_does_not_default_to_a_wildcard() -> None:
    """The console stopped needing one when it got a proxy.

    ``["*"]`` was right while the console was a static site calling this API
    from the browser. Slice 8 put a Next server in front of it, so every console
    call is same-origin now and the rider app is not a browser at all. A
    wildcard left behind is a grant nothing is asking for.

    The public tracking endpoint is the deliberate exception and sets its own
    ``Access-Control-Allow-Origin: *`` — see
    ``test_public_tracking_is_readable_from_any_origin``, which is what stops
    this narrowing from breaking a fleet's customer opening a link.
    """
    from app.core.config import Settings

    assert "*" not in Settings().cors_origins
