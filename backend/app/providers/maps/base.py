"""Geocoding / routing provider interface."""
from __future__ import annotations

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

    async def autocomplete(self, query: str) -> list[PlaceSuggestion]:
        ...

    async def resolve(self, place_id: str) -> GeoPoint:
        """Resolve a suggestion's ``place_id`` to coordinates + formatted address."""
        ...

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        """Return the road distance between two points in kilometres."""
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
