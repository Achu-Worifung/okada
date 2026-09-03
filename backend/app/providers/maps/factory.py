"""Selects the geo provider implementation based on configuration.

Two entry points. :func:`build_geo_provider` picks one provider from config and
is what callers without a database session use. :func:`build_cascade` wraps that
choice in the cost-avoiding cascade — address book, cache, digital addresses,
then paid escalation — and needs a session for the two free steps that read the
database. See :mod:`app.providers.maps.cascade` for why the order is what it is.
"""
from __future__ import annotations

from app.core.config import Settings
from app.providers.maps.base import GeoProvider
from app.providers.maps.fake import FakeGeoProvider
from app.providers.maps.google import GoogleGeoProvider
from app.providers.maps.photon import PhotonGeoProvider


def build_geo_provider(settings: Settings) -> GeoProvider:
    if not settings.maps_provider_live:
        return FakeGeoProvider()
    # Both live providers search worldwide unless MAPS_COUNTRY_CODE narrows them.
    scope = {
        "country_code": settings.maps_country_code,
        "bias": settings.maps_search_bias,
    }
    if settings.google_maps_api_key:
        return GoogleGeoProvider(api_key=settings.google_maps_api_key, **scope)
    # Live but no Google key — free OpenStreetMap stack (Photon + OSRM).
    return PhotonGeoProvider(**scope)


def build_cascade(settings: Settings, session, *, user_id=None) -> GeoProvider:
    """The full cost-avoiding stack for one fleet.

    Google is not cascaded: a tenant that brought a Google key is paying for
    Google's answers and should get them, and Google's opaque place ids cannot
    be cached in the ``osm:`` form the other steps share anyway. Everyone else
    gets the free stack with three ways to avoid calling it.
    """
    base = build_geo_provider(settings)
    if isinstance(base, (FakeGeoProvider, GoogleGeoProvider)):
        return base

    from app.modules.metering.geocoding import GeocodeCacheStore, SavedPlaceLookup
    from app.providers.maps.cascade import CascadeGeoProvider
    from app.providers.maps.ghanapost import HttpDigitalAddressResolver
    from app.providers.maps.locationiq import LocationIqGeocoder

    return CascadeGeoProvider(
        base,
        address_book=SavedPlaceLookup(session, user_id),
        cache=GeocodeCacheStore(session),
        # Both absent unless configured. No default endpoint for digital
        # addresses (there is no official API), and no default paid key
        # (the free tiers cover many times our volume).
        digital=(
            HttpDigitalAddressResolver(settings.ghanapost_resolver_url)
            if settings.ghanapost_resolver_url
            else None
        ),
        paid=(
            LocationIqGeocoder(
                settings.locationiq_api_key, country_code=settings.maps_country_code
            )
            if settings.locationiq_api_key
            else None
        ),
    )
