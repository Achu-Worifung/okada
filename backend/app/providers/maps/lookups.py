"""What the cascade consults before it pays anybody.

Three small Protocols rather than concrete classes, so
:class:`~app.providers.maps.cascade.CascadeGeoProvider` depends on the *shape*
of a lookup and not on the database, and the tests can substitute a dict.
"""
from __future__ import annotations

from typing import Protocol

from app.providers.maps.base import PlaceSuggestion


class AddressLookup(Protocol):
    """The fleet's own address book — its saved places.

    First in the cascade because it is both free and the best answer available:
    a courier's regular drops are places a geocoder guesses at and a dispatcher
    knows exactly.
    """

    async def search(self, query: str) -> list[PlaceSuggestion]: ...


class GeocodeCacheLookup(Protocol):
    """Addresses this fleet has already paid to resolve."""

    async def get(self, query: str) -> PlaceSuggestion | None: ...

    async def put(
        self,
        query: str,
        suggestion: PlaceSuggestion,
        *,
        source: str,
        confidence: float,
    ) -> None: ...


class DigitalAddressResolver(Protocol):
    """A GhanaPostGPS code to a place.

    Returns None when it cannot resolve one, rather than raising: a mistyped
    code is common and the cascade's answer to it is to carry on to free-text
    search, not to fail the request.
    """

    async def resolve(self, code: str) -> PlaceSuggestion | None: ...
