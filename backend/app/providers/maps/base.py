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
