"""Development/test geo provider — canned Accra places, deterministic distance."""
from __future__ import annotations

import math

from app.providers.maps.base import GeoPoint, GeoProvider, PlaceSuggestion

# Congested in-city average speed, used for the dev ETA (traffic stand-in).
_CITY_SPEED_KMH = 18.0

# A small set of real Accra locations so the dev flow feels realistic.
_PLACES: dict[str, GeoPoint] = {
    "gh-osu-oxford": GeoPoint(5.5560, -0.1820, "Osu — Oxford Street, Accra"),
    "gh-eastlegon-acmall": GeoPoint(5.6360, -0.1530, "East Legon — A&C Mall, Accra"),
    "gh-eastlegon-american": GeoPoint(5.6440, -0.1490, "East Legon — American House, Accra"),
    "gh-eastlegon-hills": GeoPoint(5.6900, -0.1100, "East Legon Hills, Adjiringanor, Accra"),
    "gh-spintex": GeoPoint(5.6260, -0.1090, "Home — Spintex Road, Accra"),
}

_SUGGESTIONS = [
    PlaceSuggestion("gh-eastlegon-acmall", "East Legon — A&C Mall", "Lagos Avenue, Accra"),
    PlaceSuggestion("gh-eastlegon-american", "East Legon — American House", "Boundary Road, Accra"),
    PlaceSuggestion("gh-eastlegon-hills", "East Legon Hills", "Adjiringanor, Accra"),
    PlaceSuggestion("gh-osu-oxford", "Osu — Oxford Street", "Oxford Street, Accra"),
    PlaceSuggestion("gh-spintex", "Home — Spintex Road", "Spintex Road, Accra"),
]


class FakeGeoProvider(GeoProvider):
    async def autocomplete(self, query: str) -> list[PlaceSuggestion]:
        q = query.strip().lower()
        if not q:
            return _SUGGESTIONS
        return [s for s in _SUGGESTIONS if q in s.title.lower() or q in s.subtitle.lower()]

    async def resolve(self, place_id: str) -> GeoPoint:
        return _PLACES.get(place_id, GeoPoint(5.6037, -0.1870, "Accra, Ghana"))

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        return round(_haversine_km(origin, destination), 2)

    async def travel_time_minutes(
        self, origin: GeoPoint, destination: GeoPoint
    ) -> float:
        # Deterministic congested-city estimate — a stand-in for live traffic in
        # dev, slower than the free-flow speed used elsewhere so the two differ.
        km = _haversine_km(origin, destination)
        return round(max(1.0, km / _CITY_SPEED_KMH * 60), 1)

    async def route(self, origin: GeoPoint, destination: GeoPoint) -> list[GeoPoint]:
        # No real roads in dev — return an interpolated straight path so the
        # client still receives a valid multi-point polyline.
        steps = 8
        return [
            GeoPoint(
                lat=origin.lat + (destination.lat - origin.lat) * i / steps,
                lng=origin.lng + (destination.lng - origin.lng) * i / steps,
                address="",
            )
            for i in range(steps + 1)
        ]


def _haversine_km(a: GeoPoint, b: GeoPoint) -> float:
    radius = 6371.0
    d_lat = math.radians(b.lat - a.lat)
    d_lng = math.radians(b.lng - a.lng)
    h = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(a.lat)) * math.cos(math.radians(b.lat)) * math.sin(d_lng / 2) ** 2
    )
    return radius * 2 * math.asin(math.sqrt(h))
