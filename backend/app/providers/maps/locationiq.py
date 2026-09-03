"""LocationIQ — the paid escalation, which in practice is free.

Reached only when the free stack returns nothing, and only when a key is
configured, which by default it is not. LocationIQ allows 5,000 requests a day
at no cost — roughly 2,500 deliveries, far past anything this product will see
before it is profitable — and the geocode cache means a hard address is paid for
once, ever.

So this exists for the day a fleet complains about a bad pin, not for routine
traffic. Only ``autocomplete`` is implemented, because that is the only step
that ever escalates; routing stays on OSRM, which is free and good.
"""
from __future__ import annotations

import httpx

from app.core.logging import get_logger
from app.providers.maps.base import GeoPoint, PlaceSuggestion

logger = get_logger(__name__)

_SEARCH_URL = "https://us1.locationiq.com/v1/search"
_LIMIT = 5


class LocationIqGeocoder:
    """Free-text search only — an escalation step, not a whole provider."""

    def __init__(self, api_key: str, *, country_code: str | None = None) -> None:
        self._api_key = api_key
        self._country_code = country_code.lower() if country_code else None

    async def autocomplete(
        self, query: str, *, near: GeoPoint | None = None
    ) -> list[PlaceSuggestion]:
        params = {
            "key": self._api_key,
            "q": query,
            "format": "json",
            "limit": str(_LIMIT),
        }
        if self._country_code:
            params["countrycodes"] = self._country_code
        try:
            async with httpx.AsyncClient(timeout=8) as client:
                response = await client.get(_SEARCH_URL, params=params)
                response.raise_for_status()
                results = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # An escalation that fails leaves the caller exactly where it was —
            # with no suggestions — so this degrades rather than raising.
            logger.info("locationiq_failed", error=str(exc))
            return []

        if not isinstance(results, list):
            return []
        suggestions: list[PlaceSuggestion] = []
        for item in results:
            try:
                lat, lng = float(item["lat"]), float(item["lon"])
                address = str(item.get("display_name", query))
            except (KeyError, TypeError, ValueError):
                continue
            suggestions.append(
                PlaceSuggestion(
                    place_id=f"osm:{lat},{lng}:{address}",
                    title=address.split(",")[0],
                    subtitle=address,
                )
            )
        return suggestions
