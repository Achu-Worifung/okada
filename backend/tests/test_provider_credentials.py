"""A fleet's own provider keys: encrypted, write-only, and never in the overlay.

The cheap tier is cheap because the fleet brings its own SMS and maps accounts.
That is an honest trade, and it means this database holds *other companies'* API
keys — so a dump of ``tenant_settings`` must not be a working set of provider
logins for a dozen Ghanaian couriers, and a signed-in console must not be a way
to harvest them.
"""
from __future__ import annotations

import uuid

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.secrets import decrypt, encrypt, mask
from app.modules.enums import FleetRole
from app.modules.fleet.models import FleetUser
from app.modules.tenant_settings.models import TenantSettings

_SIGNUP = {
    "email": "owner@acme.gh",
    "password": "hunter2hunter2",
    "company": "Acme Couriers",
}
_KEY = "ark_live_9f3c2b7a1e5d"


async def _console(client: AsyncClient) -> dict[str, str]:
    response = await client.post("/api/v1/fleet/register", json=_SIGNUP)
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# -- the cipher -------------------------------------------------------------


def test_a_credential_round_trips() -> None:
    assert decrypt(encrypt(_KEY)) == _KEY


def test_the_stored_form_is_not_the_key() -> None:
    stored = encrypt(_KEY)
    assert _KEY not in stored
    assert "ark_live" not in stored


def test_two_encryptions_of_one_key_differ() -> None:
    """Fernet carries a random IV, so identical keys do not produce identical
    ciphertext — otherwise the column would leak which fleets share a provider
    account just by comparing rows."""
    assert encrypt(_KEY) != encrypt(_KEY)


def test_a_ciphertext_we_cannot_read_degrades_rather_than_explodes() -> None:
    """A rotated key or a row copied between environments must read as "no key
    configured" — which every caller already handles by falling back to the free
    provider — rather than take a fleet's whole console down over a setting."""
    assert decrypt("not-a-fernet-token") is None


def test_a_mask_shows_recognition_not_the_key() -> None:
    hint = mask(encrypt(_KEY))
    assert hint is not None
    assert _KEY not in hint
    assert hint.endswith(_KEY[-4:]), "enough to recognise which key was pasted"
    assert len(hint) < len(_KEY)


def test_nothing_stored_masks_to_none_not_to_dots() -> None:
    """"Not set" and "set but hidden" are different statements to a fleet
    deciding whose account they are spending."""
    assert mask("") is None
    assert mask(None) is None


# -- the API ----------------------------------------------------------------


async def test_a_key_is_stored_encrypted_and_never_returned(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await _console(client)

    saved = await client.put(
        "/api/v1/fleet/integrations",
        json={"sms_api_key": _KEY},
        headers=headers,
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["sms_api_key_set"] is True
    assert _KEY not in saved.text, "the console must never see the key back"
    assert body["sms_api_key_hint"].endswith(_KEY[-4:])

    async with sessionmaker() as session:
        row = (await session.execute(select(TenantSettings))).scalar_one()
    assert row.sms_api_key_encrypted != _KEY
    assert _KEY not in row.sms_api_key_encrypted, "plaintext reached the table"
    assert decrypt(row.sms_api_key_encrypted) == _KEY


async def test_the_general_settings_api_neither_reads_nor_writes_credentials(
    client: AsyncClient
) -> None:
    """Two doors, and only one opens onto secrets.

    ``TenantSettingsRead`` enumerates its own fields and ``TenantSettingsUpdate``
    is filtered through ``SETTINGS_FIELD_BY_COLUMN``, so this is structural
    rather than a rule somebody has to remember.
    """
    headers = await _console(client)
    await client.put(
        "/api/v1/fleet/integrations", json={"sms_api_key": _KEY}, headers=headers
    )

    read = await client.get("/api/v1/fleet/settings", headers=headers)
    assert read.status_code == 200
    assert "sms_api_key" not in read.text
    assert _KEY not in read.text

    refused = await client.patch(
        "/api/v1/fleet/settings",
        json={"sms_api_key_encrypted": "smuggled"},
        headers=headers,
    )
    assert refused.status_code == 422, refused.text


async def test_clearing_a_key_hands_the_fleet_back_to_our_account(
    client: AsyncClient
) -> None:
    """An empty string means "stop using my account". Omission cannot mean that
    — it is what every unrelated edit sends."""
    headers = await _console(client)
    await client.put(
        "/api/v1/fleet/integrations", json={"sms_api_key": _KEY}, headers=headers
    )

    untouched = await client.put(
        "/api/v1/fleet/integrations",
        json={"sms_provider": "arkesel"},
        headers=headers,
    )
    assert untouched.json()["sms_api_key_set"] is True, "omission left it alone"

    cleared = await client.put(
        "/api/v1/fleet/integrations", json={"sms_api_key": ""}, headers=headers
    )
    assert cleared.json()["sms_api_key_set"] is False
    assert cleared.json()["sms_api_key_hint"] is None


async def test_only_an_owner_sees_which_accounts_we_hold_keys_to(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    headers = await _console(client)
    async with sessionmaker() as session:
        account = (await session.execute(select(FleetUser))).scalar_one()
        account.role = FleetRole.DISPATCHER
        await session.commit()

    assert (
        await client.get("/api/v1/fleet/integrations", headers=headers)
    ).status_code == 403
    assert (
        await client.put(
            "/api/v1/fleet/integrations",
            json={"sms_api_key": _KEY},
            headers=headers,
        )
    ).status_code == 403


async def test_the_audit_records_the_change_but_not_the_key(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """An audit log is read far more widely than the table it describes, so
    writing the secret into it would undo the encryption beside it."""
    from app.modules.tenant_settings.models import TenantSettingsAudit

    headers = await _console(client)
    await client.put(
        "/api/v1/fleet/integrations", json={"sms_api_key": _KEY}, headers=headers
    )

    async with sessionmaker() as session:
        rows = (
            (await session.execute(select(TenantSettingsAudit))).scalars().all()
        )
    entries = [r for r in rows if r.field == "sms_api_key_encrypted"]
    assert [e.new_value for e in entries] == ["set"]
    assert all(_KEY not in (r.new_value + r.old_value) for r in rows)


async def test_one_fleets_credentials_are_invisible_to_another(
    client: AsyncClient, rival_tenant: uuid.UUID
) -> None:
    from app.core.tenancy import current_tenant_id

    ours = await _console(client)
    await client.put(
        "/api/v1/fleet/integrations", json={"sms_api_key": _KEY}, headers=ours
    )

    token = current_tenant_id.set(rival_tenant)
    try:
        rival = await client.post(
            "/api/v1/fleet/register",
            json={**_SIGNUP, "email": "owner@rival.gh", "company": "Rival"},
        )
    finally:
        current_tenant_id.reset(token)
    theirs = {"Authorization": f"Bearer {rival.json()['access_token']}"}

    read = await client.get("/api/v1/fleet/integrations", headers=theirs)
    assert read.status_code == 200, read.text
    assert read.json()["sms_api_key_set"] is False
    assert _KEY not in read.text


# -- what the fleet is actually running on ----------------------------------


async def test_a_fleets_own_key_is_what_its_provider_is_built_with(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The whole point of bring-your-own: the key reaches the provider, without
    any factory learning about tenancy."""
    from app.modules.tenant_settings.runtime import load_runtime_settings

    headers = await _console(client)
    await client.put(
        "/api/v1/fleet/integrations",
        json={"maps_api_key": "google-key-of-this-fleet"},
        headers=headers,
    )

    async with sessionmaker() as session:
        resolved = await load_runtime_settings(session)
    assert resolved.google_maps_api_key == "google-key-of-this-fleet"


async def test_a_fleet_with_no_key_of_its_own_runs_on_ours(
    client: AsyncClient, sessionmaker: async_sessionmaker[AsyncSession]
) -> None:
    """The other half of the trade: a higher tier gets managed credentials."""
    from app.modules.tenant_settings.runtime import load_runtime_settings

    await _console(client)
    settings = get_settings()
    async with sessionmaker() as session:
        resolved = await load_runtime_settings(session)
    assert resolved.arkesel_api_key == settings.arkesel_api_key
