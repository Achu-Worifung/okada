"""Selects the geo provider implementation based on configuration."""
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
