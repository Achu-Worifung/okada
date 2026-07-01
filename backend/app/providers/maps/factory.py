"""Selects the geo provider implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.maps.base import GeoProvider
from app.providers.maps.fake import FakeGeoProvider
from app.providers.maps.google import GoogleGeoProvider


def build_geo_provider(settings: Settings) -> GeoProvider:
    if settings.providers_live and settings.google_maps_api_key:
        return GoogleGeoProvider(api_key=settings.google_maps_api_key)
    return FakeGeoProvider()
