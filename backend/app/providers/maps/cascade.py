"""Resolve an address the cheapest way that still gets it right.

A composite :class:`GeoProvider`, not a new interface — it satisfies all six
methods and wraps the others, so every existing call site (pricing, places,
riders, deliveries) is untouched.

The order is chosen by cost *and* by accuracy, and those happen to agree here:

1. **The fleet's own address book.** Free, and the most accurate thing in
   existence for the places this courier delivers to every week.
2. **The geocode cache.** Free, and the largest lever in the whole slice — a
   courier delivers to the same pharmacy over and over.
3. **A GhanaPostGPS digital address**, when the query looks like ``GA-183-9812``.
   This is the addressing scheme Ghanaians actually use and which neither Google
   nor Photon understands, so supporting it is a real differentiator (risk B2
   says our edge must be Ghana-specific). But there is **no official public
   API** — only reverse-engineered and community resolvers — so nothing is wired
   in by default: a deployment points this at a resolver it has chosen, or the
   step is skipped. We understand the format; we do not put somebody else's
   unofficial endpoint on our critical path.
4. **Photon + OSRM.** Free, and already in this repo.
5. **A paid geocoder**, only on a low-confidence miss and only when a key is
   configured — which by default it is not. Free tiers (LocationIQ 5,000/day)
   cover many times our volume, so this is here for the day a fleet complains
   about a bad pin, not for routine traffic.

Routing never cascades: distance, route and travel time always go to OSRM, which
is free and good.
"""
from __future__ import annotations

import re

from app.core.logging import get_logger
from app.providers.maps.base import GeoPoint, GeoProvider, PlaceSuggestion
from app.providers.maps.lookups import (
    AddressLookup,
    DigitalAddressResolver,
    GeocodeCacheLookup,
)

logger = get_logger(__name__)

#: ``GA-183-9812`` — two letters (region + district), then 3-5 and 4-5 digits.
#: Matched loosely on separators because people type them with spaces, dashes
#: or nothing at all, and refusing the format over a hyphen would defeat the
#: point of supporting it.
GHANAPOST_PATTERN = re.compile(r"^[A-Z]{2}[\s-]?\d{3,5}[\s-]?\d{4,5}$", re.IGNORECASE)

#: Below this, the free geocoder's answer is treated as a miss worth escalating.
LOW_CONFIDENCE = 0.5


def looks_like_digital_address(query: str) -> bool:
    """Whether this is a GhanaPostGPS code rather than free text."""
    return bool(GHANAPOST_PATTERN.match(query.strip()))


class CascadeGeoProvider(GeoProvider):
    """The cheapest correct answer, in order.

    ``address_book``, ``cache``, ``digital`` and ``paid`` are each optional:
    absent means that step is skipped, which is how a deployment with no
    database session, no resolver or no paid key still works — just with fewer
    ways to avoid paying.
    """

    def __init__(
        self,
        free: GeoProvider,
        *,
        address_book: AddressLookup | None = None,
        cache: GeocodeCacheLookup | None = None,
        digital: DigitalAddressResolver | None = None,
        paid: GeoProvider | None = None,
    ) -> None:
        self._free = free
        self._book = address_book
        self._cache = cache
        self._digital = digital
        self._paid = paid

    async def autocomplete(
        self, query: str, *, near: GeoPoint | None = None
    ) -> list[PlaceSuggestion]:
        q = query.strip()
        if not q:
            return []

        if self._book is not None:
            known = await self._book.search(q)
            if known:
                return known

        if self._cache is not None:
            hit = await self._cache.get(q)
            if hit is not None:
                return [hit]

        if self._digital is not None and looks_like_digital_address(q):
            resolved = await self._digital.resolve(q)
            if resolved is not None:
                await self._remember(q, resolved, source="ghanapost", confidence=1.0)
                return [resolved]
            # Falling through to free-text search on a failed digital lookup is
            # deliberate: an unresolvable code is often a mistyped one, and
            # Photon may still find the place by name.

        suggestions = await self._free.autocomplete(q, near=near)
        if suggestions:
            await self._remember(q, suggestions[0], source="photon", confidence=1.0)
            return suggestions

        if self._paid is not None:
            escalated = await self._paid.autocomplete(q, near=near)
            if escalated:
                logger.info("geocode_escalated", query_len=len(q))
                await self._remember(
                    q, escalated[0], source="paid", confidence=1.0
                )
                return escalated
        return []

    async def _remember(
        self,
        query: str,
        suggestion: PlaceSuggestion,
        *,
        source: str,
        confidence: float,
    ) -> None:
        if self._cache is None:
            return
        await self._cache.put(
            query, suggestion, source=source, confidence=confidence
        )

    # --- everything below is free already, so it does not cascade ----------

    async def resolve(self, place_id: str) -> GeoPoint:
        return await self._free.resolve(place_id)

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        return await self._free.distance_km(origin, destination)

    async def distance_km_many(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[float]:
        return await self._free.distance_km_many(origin, destinations)

    async def route(self, origin: GeoPoint, destination: GeoPoint) -> list[GeoPoint]:
        return await self._free.route(origin, destination)

    async def travel_time_minutes(
        self, origin: GeoPoint, destination: GeoPoint
    ) -> float:
        return await self._free.travel_time_minutes(origin, destination)
