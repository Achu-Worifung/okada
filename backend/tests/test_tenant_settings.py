"""Operator-tunable platform settings.

These knobs used to be environment variables. Now they are a row an operator
edits from the admin console, overlaid onto the config object every request. The
tests that matter here are the ones about that overlay: that a stored value beats
the environment, that it reaches real behaviour without a restart, that the
"unset" spellings survive the round trip, and that a stored value cannot relax a
limit production enforces.
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings, get_settings
from app.modules.tenant_settings.runtime import load_runtime_settings

_ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def _admin_key(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("ADMIN_API_KEY", "test-admin-key")
    get_settings.cache_clear()
    yield
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    get_settings.cache_clear()


# --- The overlay ----------------------------------------------------------


async def test_stored_value_overrides_the_environment(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    async with sessionmaker() as session:
        settings = await load_runtime_settings(session)
        assert settings.pricing_base_fare == get_settings().pricing_base_fare

        row = await _row(session)
        row.pricing_base_fare = 99.0
        await session.flush()

        assert (await load_runtime_settings(session)).pricing_base_fare == 99.0


async def test_worldwide_search_survives_the_round_trip(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The column spells "no country restriction" ""; config spells it None.

    ``build_geo_provider`` reads config, so a mistranslation here would silently
    confine place search to a country named "".
    """
    async with sessionmaker() as session:
        assert (await load_runtime_settings(session)).maps_country_code is None

        row = await _row(session)
        row.maps_country_code = "gh"
        await session.flush()
        assert (await load_runtime_settings(session)).maps_country_code == "gh"

        row.maps_country_code = ""
        await session.flush()
        assert (await load_runtime_settings(session)).maps_country_code is None


async def test_production_still_enforces_verification(
    sessionmaker: async_sessionmaker[AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A row edit must not be able to ship unverified riders in production."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    get_settings.cache_clear()
    try:
        async with sessionmaker() as session:
            row = await _row(session)
            row.require_rider_verification = False
            await session.flush()
            settings = await load_runtime_settings(session)
            assert settings.require_rider_verification is False
            assert settings.verification_enforced is True
    finally:
        get_settings.cache_clear()


# --- The API --------------------------------------------------------------


@pytest.mark.usefixtures("_admin_key")
async def test_settings_change_is_live_without_a_restart(client: AsyncClient) -> None:
    """The whole point: a console edit changes real behaviour on the next request."""
    quote = {"distance_km": 5.0}
    before = (await client.post("/api/v1/pricing/quote", json=quote)).json()

    patched = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"pricing_base_fare": before["base_fare"] + 25},
    )
    assert patched.status_code == 200, patched.text

    after = (await client.post("/api/v1/pricing/quote", json=quote)).json()
    assert after["base_fare"] == before["base_fare"] + 25
    assert after["total_fare"] == before["total_fare"] + 25


@pytest.mark.usefixtures("_admin_key")
async def test_quote_lock_window_is_operator_tunable(client: AsyncClient) -> None:
    """The operator owns how long a quoted price is held — live, like the rate."""
    from datetime import datetime

    quote = {"distance_km": 5.0}

    short = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"pricing_quote_ttl_seconds": 60},
    )
    assert short.status_code == 200, short.text
    q1 = (await client.post("/api/v1/pricing/quote", json=quote)).json()

    await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"pricing_quote_ttl_seconds": 3600},
    )
    q2 = (await client.post("/api/v1/pricing/quote", json=quote)).json()

    # A longer window pushes the lock's expiry further out on the very next quote.
    assert datetime.fromisoformat(q2["expires_at"]) > datetime.fromisoformat(
        q1["expires_at"]
    )


@pytest.mark.usefixtures("_admin_key")
async def test_read_exposes_every_knob(client: AsyncClient) -> None:
    response = await client.get("/api/v1/admin/settings", headers=_ADMIN)
    assert response.status_code == 200, response.text
    body = response.json()
    # A sample across the groups — if the mapping drops one, this catches it.
    for field in (
        "maps_country_code",
        "pricing_per_km",
        "pricing_quote_ttl_seconds",
        "max_delivery_distance_km",
        "max_shift_hours",
        "dispatch_radius_max_km",
        "rider_available_ttl_s",
        "require_rider_verification",
        "webhook_timeout_s",
        "verification_enforced",
    ):
        assert field in body, field


@pytest.mark.usefixtures("_admin_key")
async def test_rider_available_ttl_is_operator_tunable(client: AsyncClient) -> None:
    """The offer-eligibility grace window is a stored knob the console owns."""
    patched = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"rider_available_ttl_s": 300}
    )
    assert patched.status_code == 200, patched.text

    read = await client.get("/api/v1/admin/settings", headers=_ADMIN)
    assert read.json()["rider_available_ttl_s"] == 300


@pytest.mark.usefixtures("_admin_key")
@pytest.mark.parametrize(
    ("payload", "reason"),
    [
        ({"pricing_base_fare": -1}, "a negative fare"),
        ({"maps_country_code": "ghana"}, "a country name rather than a code"),
        ({"dispatch_radius_step_km": 0}, "a step that would never widen"),
        ({"max_shift_hours": 25}, "more hours than a day has"),
        ({"maps_bias_lat": 200}, "a latitude off the planet"),
        ({"not_a_setting": 1}, "a field that does not exist"),
    ],
)
async def test_update_rejects_bad_values(
    client: AsyncClient, payload: dict, reason: str
) -> None:
    response = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json=payload
    )
    assert response.status_code == 422, f"accepted {reason}: {response.text}"


@pytest.mark.usefixtures("_admin_key")
async def test_update_rejects_a_jointly_broken_pair(client: AsyncClient) -> None:
    """Each value is in range on its own; together they'd never match a rider.

    The check runs against the merged result, so moving only one side still
    trips it.
    """
    response = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"dispatch_radius_max_km": 0.5}
    )
    assert response.status_code == 422, response.text
    assert "radius" in response.json()["error"]["message"].lower()


@pytest.mark.usefixtures("_admin_key")
async def test_search_bias_is_set_or_cleared_as_a_pair(client: AsyncClient) -> None:
    half = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"maps_bias_lat": 5.6037}
    )
    assert half.status_code == 422, half.text

    both = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"maps_bias_lat": 5.6037, "maps_bias_lng": -0.1870},
    )
    assert both.status_code == 200, both.text
    assert both.json()["maps_bias_lat"] == 5.6037

    cleared = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"maps_bias_lat": None, "maps_bias_lng": None},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["maps_bias_lat"] is None


@pytest.mark.usefixtures("_admin_key")
async def test_reporting_window_cannot_outrun_the_clearing_period(
    client: AsyncClient,
) -> None:
    """The escrow invariant. A window longer than the clearing period means a
    delivery can be disputed after its fare has already been withdrawn, which
    leaves nothing to hold and turns every upheld case into a clawback."""
    # Both default to 24h; stretching only the window trips the merged check.
    stretched = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"dispute_window_hours": 72}
    )
    assert stretched.status_code == 422, stretched.text
    assert "clearing" in stretched.json()["error"]["message"].lower()

    # Raising the clearing period first is the documented way round.
    both = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"payout_clearing_hours": 72, "dispute_window_hours": 72},
    )
    assert both.status_code == 200, both.text
    assert both.json()["dispute_window_hours"] == 72

    # And shrinking the clearing period back under the window is the same
    # broken state approached from the other side.
    shrunk = await client.patch(
        "/api/v1/admin/settings", headers=_ADMIN, json={"payout_clearing_hours": 12}
    )
    assert shrunk.status_code == 422, shrunk.text


@pytest.mark.usefixtures("_admin_key")
async def test_holding_can_be_switched_off_deliberately(client: AsyncClient) -> None:
    """A clearing period of 0 is an explicit "we accept the risk", not the
    silent version, so it is allowed to sit under any window."""
    response = await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"payout_clearing_hours": 0, "dispute_window_hours": 48},
    )
    assert response.status_code == 200, response.text
    assert response.json()["payout_clearing_hours"] == 0


def test_a_misordered_environment_refuses_to_boot() -> None:
    """Same rule, one layer earlier: these values seed the row, so a deployment
    that starts out wrong should fail loudly rather than seed a broken row."""
    with pytest.raises(ValueError, match="PAYOUT_CLEARING_HOURS"):
        Settings(payout_clearing_hours=24, dispute_window_hours=48)

    # The equal case is the intended configuration, not a near-miss.
    assert Settings(payout_clearing_hours=24, dispute_window_hours=24)


# --- The audit log --------------------------------------------------------


@pytest.mark.usefixtures("_admin_key")
async def test_every_change_is_logged(client: AsyncClient) -> None:
    await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"maps_country_code": "gh", "max_shift_hours": 6},
    )
    history = await client.get("/api/v1/admin/settings/history", headers=_ADMIN)
    assert history.status_code == 200, history.text
    logged = {c["field"]: c for c in history.json()}
    assert logged["maps_country_code"]["new_value"] == "gh"
    assert logged["max_shift_hours"]["new_value"] == "6"
    # A fingerprint of the key, never the key itself.
    assert logged["max_shift_hours"]["actor"] not in ("", "test-admin-key")


@pytest.mark.usefixtures("_admin_key")
async def test_a_no_op_write_is_not_logged(client: AsyncClient) -> None:
    """Re-saving an unchanged form must not fill the log with noise."""
    current = (await client.get("/api/v1/admin/settings", headers=_ADMIN)).json()
    await client.patch(
        "/api/v1/admin/settings",
        headers=_ADMIN,
        json={"max_shift_hours": current["max_shift_hours"]},
    )
    history = await client.get("/api/v1/admin/settings/history", headers=_ADMIN)
    assert history.json() == []


async def _row(session: AsyncSession):
    from app.modules.tenant_settings.repository import TenantSettingsRepository

    return await TenantSettingsRepository(session).get_or_create(Settings())
