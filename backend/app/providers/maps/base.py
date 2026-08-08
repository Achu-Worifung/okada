"""Geocoding / routing provider interface."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PlaceSuggestion:
    """A single place autocomplete result."""

    place_id: str
    title: str
    subtitle: str


@dataclass(frozen=True, slots=True)
class GeoPoint:
    lat: float
    lng: float
    address: str


class GeoProvider(Protocol):
    """Abstracts place search, geocoding and distance calculation."""

    async def autocomplete(
        self, query: str, *, near: GeoPoint | None = None
    ) -> list[PlaceSuggestion]:
        """Place suggestions for ``query``.

        ``near`` is where the searcher actually is, and outranks the operator's
        configured bias when given: "town hall" means the one down the road, not
        the one that happens to sort first worldwide. Nothing is excluded by it —
        a sender can still search an address across the country.
        """
        ...

    async def resolve(self, place_id: str) -> GeoPoint:
        """Resolve a suggestion's ``place_id`` to coordinates + formatted address."""
        ...

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        """Return the road distance between two points in kilometres."""
        ...

    async def distance_km_many(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[float]:
        """Road distance from ``origin`` to each of ``destinations``, in order.

        One round trip regardless of how many destinations, so callers on a
        hot path (e.g. polling for nearby riders) don't fan out N requests.
        Falls back to a straight line per destination the provider can't route.
        """
        ...

    async def route(self, origin: GeoPoint, destination: GeoPoint) -> list[GeoPoint]:
        """Return the road route between two points as an ordered polyline.

        The first and last points are the origin and destination; the points in
        between trace the actual roads. Implementations fall back to a two-point
        straight line if no route can be computed.
        """
        ...

    async def travel_time_minutes(
        self, origin: GeoPoint, destination: GeoPoint
    ) -> float:
        """Estimated driving time in minutes — **traffic-aware** where the
        provider supports it (Google reads live ``duration_in_traffic``; OSRM
        returns routed free-flow time). Implementations fall back to a
        distance ÷ average-speed estimate when routing is unavailable, so a
        caller always gets a usable number.
        """
        ...


def haversine_km(a: GeoPoint, b: GeoPoint) -> float:
    """Great-circle distance in km — the fallback when a provider can't route."""
    radius = 6371.0
    d_lat = math.radians(b.lat - a.lat)
    d_lng = math.radians(b.lng - a.lng)
    h = (
        math.sin(d_lat / 2) ** 2
        + math.cos(math.radians(a.lat)) * math.cos(math.radians(b.lat)) * math.sin(d_lng / 2) ** 2
    )
    return radius * 2 * math.asin(math.sqrt(h))
