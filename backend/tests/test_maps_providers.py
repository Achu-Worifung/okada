"""Unit tests for the batched road-distance lookup used by /riders/nearby."""
from __future__ import annotations

import pytest

from app.providers.maps.base import GeoPoint, haversine_km
from app.providers.maps.fake import FakeGeoProvider

_ORIGIN = GeoPoint(5.5560, -0.1820, "Osu — Oxford Street, Accra")
_NEAR = GeoPoint(5.5560, -0.1820, "")
_FAR = GeoPoint(5.6360, -0.1530, "")


async def test_distance_km_many_matches_individual_calls() -> None:
    provider = FakeGeoProvider()
    batched = await provider.distance_km_many(_ORIGIN, [_NEAR, _FAR])
    individual = [
        await provider.distance_km(_ORIGIN, _NEAR),
        await provider.distance_km(_ORIGIN, _FAR),
    ]
    assert batched == individual


async def test_distance_km_many_preserves_order() -> None:
    provider = FakeGeoProvider()
    batched = await provider.distance_km_many(_ORIGIN, [_FAR, _NEAR])
    assert batched[0] == pytest.approx(haversine_km(_ORIGIN, _FAR), abs=0.01)
    assert batched[1] == pytest.approx(haversine_km(_ORIGIN, _NEAR), abs=0.01)


async def test_distance_km_many_empty_destinations() -> None:
    provider = FakeGeoProvider()
    assert await provider.distance_km_many(_ORIGIN, []) == []
