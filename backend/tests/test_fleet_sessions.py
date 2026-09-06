"""Console sessions: opaque, revocable, and routed by their own tenant.

The console's front door. What it has to get right is narrow — resolve a token
to one live session, or to nothing — and the ways it can be subtly wrong are
the ways authentication is usually subtly wrong: a token that sometimes parses,
a revocation that takes effect at expiry rather than now, a lookup that reaches
into another fleet.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.modules.fleet.models import FleetSession
from app.modules.fleet.session_service import FleetSessionService
from app.modules.fleet.sessions import (
    generate_session_token,
    hash_session_token,
    tenant_from_token,
)

_SIGNUP = {
    "email": "owner@acme.gh",
    "password": "hunter2hunter2",
    "company": "Acme Couriers",
}


# -- the token ------------------------------------------------------------


def test_a_token_round_trips_its_tenant() -> None:
    tenant_id = uuid.uuid4()
    raw, prefix = generate_session_token(tenant_id)
    assert tenant_from_token(raw) == tenant_id
    assert raw.startswith(prefix)


def test_a_token_whose_random_half_contains_underscores_still_parses() -> None:
    """The regression this file exists for.

    ``secrets.token_urlsafe`` draws from an alphabet including "_", so roughly
    two in five tokens carry one in the random half. Splitting on every
    underscore rather than the first two rejects exactly those — an
    authentication failure that looks random, clears on retry, and is nearly
    impossible to reproduce on purpose.

    Constructed rather than sampled: a generated token only *usually* has the
    property, and a test that passes by luck is not a test.
    """
    tenant_id = uuid.uuid4()
    raw, _ = generate_session_token(tenant_id)
    scheme, encoded, _random = raw.split("_", 2)
    doctored = f"{scheme}_{encoded}_aaa_bbb_ccc"
    assert tenant_from_token(doctored) == tenant_id


def test_a_token_that_is_not_ours_names_no_tenant() -> None:
    for junk in ("", "nonsense", "fs_", "fs_zzzz_abc", "xx_aaaa_bbb", "fs__"):
        assert tenant_from_token(junk) is None


def test_the_stored_form_is_a_hash_not_the_token() -> None:
    raw, _ = generate_session_token(uuid.uuid4())
    digest = hash_session_token(raw)
    assert raw not in digest
    assert len(digest) == 64
    assert hash_session_token(raw) == digest, "hashing must be stable"


def test_a_token_carries_no_readable_identity() -> None:
    """Unlike the JWT it replaces, which handed its tenant, user and role to
    anyone who copied it out of storage."""
    tenant_id = uuid.uuid4()
    raw, _ = generate_session_token(tenant_id)
    _, _, random_half = raw.split("_", 2)
    assert "." not in random_half, "not a JWT — nothing here decodes"


# -- the session ----------------------------------------------------------


async def _sign_in(client: AsyncClient) -> str:
    response = await client.post("/api/v1/fleet/register", json=_SIGNUP)
    assert response.status_code == 201, response.text
    return response.json()["access_token"]


async def test_signing_in_returns_a_session_not_a_jwt(client: AsyncClient) -> None:
    token = await _sign_in(client)
    assert token.startswith("fs_")


async def test_a_session_authenticates_the_console(client: AsyncClient) -> None:
    token = await _sign_in(client)
    me = await client.get(
        "/api/v1/fleet/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert me.status_code == 200, me.text
    assert me.json()["email"] == _SIGNUP["email"]


async def test_revoking_takes_effect_on_the_next_request(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The whole reason this is a row and not a claim.

    With the thirty-day JWT it replaces, removing a dispatcher or answering a
    stolen laptop did nothing until the token expired on its own.
    """
    token = await _sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/fleet/me", headers=headers)).status_code == 200

    async with sessionmaker() as session:
        record = (await session.execute(select(FleetSession))).scalar_one()
        await FleetSessionService(session).revoke(record)
        await session.commit()

    assert (await client.get("/api/v1/fleet/me", headers=headers)).status_code == 401


async def test_an_expired_session_is_refused(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    token = await _sign_in(client)
    async with sessionmaker() as session:
        record = (await session.execute(select(FleetSession))).scalar_one()
        record.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()

    response = await client.get(
        "/api/v1/fleet/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401


async def test_revoking_every_session_signs_a_person_out_everywhere(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """What a password change and a removal from the fleet both need."""
    first = await _sign_in(client)
    second = (
        await client.post(
            "/api/v1/fleet/login",
            json={"email": _SIGNUP["email"], "password": _SIGNUP["password"]},
        )
    ).json()["access_token"]

    async with sessionmaker() as session:
        record = (await session.execute(select(FleetSession))).scalars().first()
        assert record is not None
        ended = await FleetSessionService(session).revoke_all_for_user(
            record.fleet_user_id
        )
        await session.commit()
    assert ended == 2

    for token in (first, second):
        response = await client.get(
            "/api/v1/fleet/me", headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 401


async def test_a_token_naming_another_fleet_finds_nothing(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    """The tenant segment narrows the search; it never widens it.

    Re-pointing a real token at another fleet does not reach that fleet's
    sessions — and does not reach its own any more either, because the lookup is
    now scoped somewhere the row is not. That is the property that lets this
    table sit behind a row-level-security policy instead of outside it.
    """
    token = await _sign_in(client)
    _, _, random_half = token.split("_", 2)
    from app.modules.fleet.sessions import _encode_tenant

    forged = f"fs_{_encode_tenant(rival_tenant)}_{random_half}"

    response = await client.get(
        "/api/v1/fleet/me", headers={"Authorization": f"Bearer {forged}"}
    )
    assert response.status_code == 401


async def test_no_credentials_is_refused(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/fleet/me")).status_code == 401


# -- roles ----------------------------------------------------------------


async def _account_with_role(
    client: AsyncClient,
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    email: str,
    role: str,
) -> dict[str, str]:
    from app.modules.enums import FleetRole
    from app.modules.fleet.models import FleetUser

    response = await client.post(
        "/api/v1/fleet/register",
        json={"email": email, "password": "hunter2hunter2", "company": "A Fleet"},
    )
    assert response.status_code == 201, response.text
    async with sessionmaker() as session:
        account = (
            await session.execute(select(FleetUser).where(FleetUser.email == email))
        ).scalar_one()
        account.role = FleetRole(role)
        await session.commit()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_the_first_account_for_a_fleet_owns_it(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    from app.modules.enums import FleetRole
    from app.modules.fleet.models import FleetUser

    await _sign_in(client)
    async with sessionmaker() as session:
        account = (await session.execute(select(FleetUser))).scalar_one()
    assert account.role is FleetRole.OWNER


async def test_a_viewer_can_read_but_not_change(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Someone who needs to see the board without being able to break it."""
    headers = await _account_with_role(
        client, sessionmaker, email="viewer@acme.gh", role="viewer"
    )
    assert (await client.get("/api/v1/fleet/jobs", headers=headers)).status_code == 200

    refused = await client.patch(
        "/api/v1/fleet/settings", json={"pricing_base_fare": 5.0}, headers=headers
    )
    # 403 and not 404, and this is the one place that is right: the caller is
    # inside the correct fleet and the resource plainly exists — what is missing
    # is their authority, and saying so is how they know to ask their owner.
    assert refused.status_code == 403, refused.text
    assert "owner access" in refused.json()["error"]["message"]


async def test_a_dispatcher_works_the_board_but_does_not_set_the_rate_card(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await _account_with_role(
        client, sessionmaker, email="dispatch@acme.gh", role="dispatcher"
    )
    assert (
        await client.get("/api/v1/fleet/announcements", headers=headers)
    ).status_code == 200
    refused = await client.patch(
        "/api/v1/fleet/settings", json={"pricing_base_fare": 5.0}, headers=headers
    )
    assert refused.status_code == 403


async def test_an_owner_can_do_everything_below_them(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The ladder is strict, so an owner never lacks a power a dispatcher has."""
    headers = await _account_with_role(
        client, sessionmaker, email="owner2@acme.gh", role="owner"
    )
    for path in ("/api/v1/fleet/jobs", "/api/v1/fleet/settings"):
        assert (await client.get(path, headers=headers)).status_code == 200
    changed = await client.patch(
        "/api/v1/fleet/settings", json={"pricing_base_fare": 7.5}, headers=headers
    )
    assert changed.status_code == 200, changed.text


# -- ending a session -----------------------------------------------------


async def test_signing_out_actually_signs_out(client: AsyncClient) -> None:
    """The door Slice 5 built and never opened.

    Clearing a cookie while the token stays live is the *appearance* of signing
    out — worse than not offering it, because somebody on a shared machine
    stops worrying about it.
    """
    token = await _sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.get("/api/v1/fleet/me", headers=headers)).status_code == 200

    out = await client.post("/api/v1/fleet/logout", headers=headers)
    assert out.status_code == 204, out.text
    assert (await client.get("/api/v1/fleet/me", headers=headers)).status_code == 401


async def test_signing_out_twice_is_not_an_error(client: AsyncClient) -> None:
    """A double click on Sign out is a double click, not a failure."""
    token = await _sign_in(client)
    headers = {"Authorization": f"Bearer {token}"}
    assert (await client.post("/api/v1/fleet/logout", headers=headers)).status_code == 204
    # The second call is unauthenticated now, which is the same outcome by a
    # different route — the session is gone either way.
    assert (await client.post("/api/v1/fleet/logout", headers=headers)).status_code == 401


async def test_signing_out_of_one_browser_leaves_the_other_signed_in(
    client: AsyncClient,
) -> None:
    """Sessions are per browser. Ending one must not end the rest, or "sign out"
    on a shared machine would knock someone off their own phone."""
    first = await _sign_in(client)
    second = (
        await client.post(
            "/api/v1/fleet/login",
            json={"email": _SIGNUP["email"], "password": _SIGNUP["password"]},
        )
    ).json()["access_token"]

    await client.post(
        "/api/v1/fleet/logout", headers={"Authorization": f"Bearer {first}"}
    )
    assert (
        await client.get(
            "/api/v1/fleet/me", headers={"Authorization": f"Bearer {second}"}
        )
    ).status_code == 200


async def test_a_person_can_see_where_they_are_signed_in(
    client: AsyncClient,
) -> None:
    token = await _sign_in(client)
    await client.post(
        "/api/v1/fleet/login",
        json={"email": _SIGNUP["email"], "password": _SIGNUP["password"]},
    )

    listed = await client.get(
        "/api/v1/fleet/sessions", headers={"Authorization": f"Bearer {token}"}
    )
    assert listed.status_code == 200, listed.text
    rows = listed.json()
    assert len(rows) == 2
    assert sum(1 for r in rows if r["current"]) == 1, "exactly one is this device"
    # Nothing replayable is handed back — a prefix recognises a session, it does
    # not authenticate one.
    assert all(not r["token_prefix"].endswith(token[-8:]) for r in rows)
    assert token not in listed.text


async def test_revoking_the_laptop_left_in_a_taxi(client: AsyncClient) -> None:
    keep = await _sign_in(client)
    lost = (
        await client.post(
            "/api/v1/fleet/login",
            json={"email": _SIGNUP["email"], "password": _SIGNUP["password"]},
        )
    ).json()["access_token"]

    mine = {"Authorization": f"Bearer {keep}"}
    rows = (await client.get("/api/v1/fleet/sessions", headers=mine)).json()
    other = next(r for r in rows if not r["current"])

    gone = await client.delete(f"/api/v1/fleet/sessions/{other['id']}", headers=mine)
    assert gone.status_code == 204, gone.text

    assert (
        await client.get(
            "/api/v1/fleet/me", headers={"Authorization": f"Bearer {lost}"}
        )
    ).status_code == 401
    assert (await client.get("/api/v1/fleet/me", headers=mine)).status_code == 200


async def test_you_cannot_revoke_a_session_that_is_not_yours(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """Somebody else's session is *not found*, not forbidden — confirming an id
    exists is already more than a caller needs."""
    mine = await _account_with_role(
        client, sessionmaker, email="a@acme.gh", role="owner"
    )
    theirs_token = (
        await client.post(
            "/api/v1/fleet/register",
            json={
                "email": "b@acme.gh",
                "password": "hunter2hunter2",
                "company": "A Fleet",
            },
        )
    ).json()["access_token"]
    theirs = {"Authorization": f"Bearer {theirs_token}"}

    their_id = (await client.get("/api/v1/fleet/sessions", headers=theirs)).json()[0]["id"]
    refused = await client.delete(f"/api/v1/fleet/sessions/{their_id}", headers=mine)
    assert refused.status_code == 404, refused.text
    # And theirs still works.
    assert (await client.get("/api/v1/fleet/me", headers=theirs)).status_code == 200
