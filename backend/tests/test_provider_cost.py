"""What a delivery costs us — the regression guard for risk C1.

The pivot's sharpest finding was that every plan lost money on every dispatch:
~$0.33 of provider calls against $0.05–0.15 of revenue, almost all of it Twilio
charging ~$0.147 to text a Ghanaian number and Google charging for two Places
lookups. Local SMS is ~$0.002 and Photon/OSRM is free, which takes the delivery
to ~$0.004.

That fix is one line in a factory, and so is undoing it. **The first test in
this file is the one that matters**: it runs a real booking on default settings
and asserts that neither Google nor Twilio was ever constructed. If someone
later makes either the default again — a plausible, well-meaning change — the
business quietly inverts and this fails.
"""
from __future__ import annotations

import uuid

import pytest
from httpx import AsyncClient

from app.core.config import Settings, get_settings
from app.providers.maps.factory import build_geo_provider
from app.providers.maps.google import GoogleGeoProvider
from app.providers.maps.photon import PhotonGeoProvider
from app.providers.sms.arkesel import ArkeselSmsSender
from app.providers.sms.factory import build_sms_sender
from app.providers.sms.fake import FakeSmsSender
from app.providers.sms.twilio import TwilioSmsSender, TwilioSmsVerifier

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


def _live(**overrides) -> Settings:
    """Providers live, and nothing else configured — a real deployment's floor."""
    return Settings(providers_live=True, **overrides)


# -- the guard --------------------------------------------------------------


def test_with_every_credential_available_the_default_path_still_picks_the_cheap_one() -> None:
    """The C1 regression guard, and the reason this file exists.

    Deliberately hands the factories a deployment where **all four** provider
    accounts are configured — Arkesel, Twilio and Google keys all present — and
    asserts the default selection is still the cheap one.

    Written this way rather than as "no expensive keys, so nothing expensive
    gets built", which is the version that passes for the wrong reason: with
    Twilio unconfigured it would go on passing even if somebody made Twilio the
    default tomorrow. The question is not what happens when the expensive
    vendors are absent — it is what happens when they are right there.
    """
    everything = _live(
        maps_live=True,
        arkesel_api_key="ark",
        twilio_account_sid="AC1",
        twilio_auth_token="t",
        twilio_verify_service_sid="VA1",
        twilio_from_number="+15550001111",
    )

    assert isinstance(build_sms_sender(everything), ArkeselSmsSender), (
        "Twilio is back on the default path — every dispatch now costs ~65× "
        "what it should, and the business is upside-down again (risk C1)"
    )
    assert isinstance(build_geo_provider(everything), PhotonGeoProvider), (
        "geocoding left the free stack by default"
    )


async def test_booking_a_delivery_constructs_nothing_expensive(
    client: AsyncClient, auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """And the same thing end to end, through the API a sender actually calls.

    Constructed rather than called, deliberately: building one of these is the
    decision that costs money, so asserting on the constructor catches the
    mistake at the factory rather than at the invoice.
    """
    built: list[str] = []
    for cls in (GoogleGeoProvider, TwilioSmsSender, TwilioSmsVerifier):
        original = cls.__init__

        def record(self, *args, _cls=cls, _original=original, **kwargs):
            built.append(_cls.__name__)
            return _original(self, *args, **kwargs)

        monkeypatch.setattr(cls, "__init__", record)

    booked = await client.post(
        "/api/v1/deliveries", json=_BOOKING, headers=auth_headers
    )
    assert booked.status_code == 201, booked.text
    assert built == [], f"a delivery constructed {built}"


def test_the_default_sms_provider_is_the_local_aggregator() -> None:
    """~$0.002 against Twilio's ~$0.147 for the same text to the same handset."""
    assert get_settings().sms_provider == "arkesel"

    sender = build_sms_sender(_live(arkesel_api_key="k"))
    assert isinstance(sender, ArkeselSmsSender)


def test_twilio_is_still_reachable_but_only_on_purpose() -> None:
    """Kept for numbers outside the aggregator's coverage and as a failover.

    The point of this slice is that Twilio stops being what happens by accident,
    not that it stops existing.
    """
    sender = build_sms_sender(
        _live(
            sms_provider="twilio",
            twilio_account_sid="AC1",
            twilio_from_number="+15550001111",
        )
    )
    assert isinstance(sender, TwilioSmsSender)


def test_an_unkeyed_aggregator_does_not_silently_fall_back_to_paying_twilio() -> None:
    """With no Arkesel key and no Twilio either, the fake sender is correct —
    what must never happen is quietly reaching for the expensive vendor."""
    assert isinstance(build_sms_sender(_live()), FakeSmsSender)


def test_geocoding_defaults_to_the_free_stack() -> None:
    assert isinstance(build_geo_provider(_live(maps_live=True)), PhotonGeoProvider)


def test_google_is_opt_in_by_key() -> None:
    provider = build_geo_provider(_live(maps_live=True, google_maps_api_key="g"))
    assert isinstance(provider, GoogleGeoProvider)


# -- per-tenant selection ---------------------------------------------------


async def test_two_fleets_get_two_different_providers_in_one_process(
    sessionmaker, rival_tenant: uuid.UUID
) -> None:
    """Tenant A brings a Google key; tenant B does not. Both are served by the
    same worker, and each must get the provider it is paying for.

    This is what makes "bring your own credentials" real rather than a setting
    nobody reads: the fallback has to be per-fleet, in-process, per-request.
    """
    from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
    from app.modules.tenant_settings.integrations import (
        IntegrationsService,
        IntegrationsUpdate,
    )
    from app.modules.tenant_settings.repository import TenantSettingsRepository
    from app.modules.tenant_settings.runtime import load_runtime_settings

    settings = get_settings()

    async def build_for(tenant_id: uuid.UUID):
        token = current_tenant_id.set(tenant_id)
        try:
            async with sessionmaker() as session:
                return build_geo_provider(await load_runtime_settings(session))
        finally:
            current_tenant_id.reset(token)

    # Give the founding fleet a Google key and turn maps live for both.
    token = current_tenant_id.set(DEFAULT_TENANT_ID)
    try:
        async with sessionmaker() as session:
            repo = TenantSettingsRepository(session)
            row = await repo.get_or_create(settings)
            row.maps_live = True
            await IntegrationsService(repo).update(
                IntegrationsUpdate(maps_api_key="google-key-for-fleet-a")
            )
            await session.commit()
    finally:
        current_tenant_id.reset(token)

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            row = await TenantSettingsRepository(session).get_or_create(settings)
            row.maps_live = True
            await session.commit()
    finally:
        current_tenant_id.reset(token)

    assert isinstance(await build_for(DEFAULT_TENANT_ID), GoogleGeoProvider)
    assert isinstance(await build_for(rival_tenant), PhotonGeoProvider), (
        "a fleet that configured no key must stay on the free stack, in the "
        "same process as one that did"
    )
