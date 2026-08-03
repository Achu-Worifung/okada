"""Unit tests for the geo providers: batched road distance and search scope."""
from __future__ import annotations

import pytest

from app.providers.maps.base import GeoPoint, haversine_km
from app.providers.maps.fake import FakeGeoProvider
from app.providers.maps.google import GoogleGeoProvider
from app.providers.maps.photon import PhotonGeoProvider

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


def _capture(provider: object, payload: dict) -> dict[str, str]:
    """Stub the provider's HTTP call, returning the params dict it was sent."""
    seen: dict[str, str] = {}

    async def _get(url: str, params: dict[str, str]) -> dict:
        seen.update(params)
        return payload

    provider._get = _get  # type: ignore[attr-defined]
    return seen


def _photon_feature(name: str, countrycode: str) -> dict:
    return {
        "geometry": {"coordinates": [-0.187, 5.6037]},
        "properties": {"name": name, "countrycode": countrycode, "country": "Somewhere"},
    }


async def test_search_is_worldwide_by_default() -> None:
    """No country configured → neither provider constrains the query."""
    photon = PhotonGeoProvider()
    photon_params = _capture(photon, {"features": []})
    await photon.autocomplete("Main Street")
    assert "countrycode" not in photon_params
    assert "lat" not in photon_params and "lon" not in photon_params

    google = GoogleGeoProvider(api_key="test-key")
    google_params = _capture(google, {"predictions": []})
    await google.autocomplete("Main Street")
    assert "components" not in google_params
    assert "locationbias" not in google_params


async def test_google_restricts_to_configured_country() -> None:
    google = GoogleGeoProvider(api_key="test-key", country_code="GH", bias=(5.6037, -0.187))
    params = _capture(google, {"predictions": []})
    await google.autocomplete("A&C Mall")
    assert params["components"] == "country:gh"
    assert params["locationbias"] == "point:5.6037,-0.187"


async def test_photon_drops_results_outside_the_configured_country() -> None:
    # Photon has no country parameter, so the filter is applied to the response.
    photon = PhotonGeoProvider(country_code="gh", bias=(5.6037, -0.187))
    params = _capture(
        photon,
        {"features": [_photon_feature("Accra Mall", "GH"), _photon_feature("Lagos Mall", "NG")]},
    )
    results = await photon.autocomplete("Mall")
    assert [r.title for r in results] == ["Accra Mall"]
    assert params["lat"] == "5.603700" and params["lon"] == "-0.187000"


async def test_photon_keeps_foreign_results_when_unrestricted() -> None:
    photon = PhotonGeoProvider()
    _capture(
        photon,
        {"features": [_photon_feature("Accra Mall", "GH"), _photon_feature("Lagos Mall", "NG")]},
    )
    results = await photon.autocomplete("Mall")
    assert [r.title for r in results] == ["Accra Mall", "Lagos Mall"]
