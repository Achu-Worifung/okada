"""Tests for the traffic-aware ETA endpoint (fake provider is deterministic)."""
from __future__ import annotations

from httpx import AsyncClient

# Osu → East Legon (the fake provider's canned Accra coordinates).
_NEAR = {"pickup_lat": 5.5560, "pickup_lng": -0.1820, "dropoff_lat": 5.5600, "dropoff_lng": -0.1800}
_FAR = {"pickup_lat": 5.5560, "pickup_lng": -0.1820, "dropoff_lat": 5.6900, "dropoff_lng": -0.1100}


async def test_eta_returns_minutes_and_distance(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    res = await client.post("/api/v1/pricing/eta", json=_FAR, headers=auth_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["eta_min"] >= 1
    assert body["distance_km"] > 0


async def test_eta_grows_with_distance(
    client: AsyncClient, auth_headers: dict[str, str]
) -> None:
    near = (await client.post("/api/v1/pricing/eta", json=_NEAR, headers=auth_headers)).json()
    far = (await client.post("/api/v1/pricing/eta", json=_FAR, headers=auth_headers)).json()
    assert far["eta_min"] > near["eta_min"]
    assert far["distance_km"] > near["distance_km"]


async def test_google_eta_falls_back_when_directions_unavailable() -> None:
    """A Google outage must not propagate — base.GeoProvider promises callers
    always get a usable number, and /pricing/eta has no fallback of its own."""
    from app.core.exceptions import ProviderError
    from app.providers.maps.base import GeoPoint
    from app.providers.maps.google import GoogleGeoProvider

    provider = GoogleGeoProvider(api_key="test-key")

    async def _boom(url: str, params: dict[str, str]) -> dict:
        raise ProviderError("Maps provider request failed.")

    provider._get = _boom  # type: ignore[method-assign]

    a = GeoPoint(5.5560, -0.1820, "")
    b = GeoPoint(5.6900, -0.1100, "")
    minutes = await provider.travel_time_minutes(a, b)
    assert minutes >= 1.0


async def test_fake_provider_eta_is_traffic_slower_than_freeflow() -> None:
    # The dev ETA uses a congested speed, so it's slower than the ~25km/h
    # free-flow figure the nearby-rider ETA assumes for the same distance.
    from app.providers.maps.base import GeoPoint
    from app.providers.maps.fake import FakeGeoProvider

    provider = FakeGeoProvider()
    a = GeoPoint(5.5560, -0.1820, "")
    b = GeoPoint(5.6900, -0.1100, "")
    minutes = await provider.travel_time_minutes(a, b)
    km = await provider.distance_km(a, b)
    freeflow_min = km / 25.0 * 60
    assert minutes > freeflow_min
