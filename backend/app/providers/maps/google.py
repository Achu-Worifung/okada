"""Google Maps Platform implementation of :class:`GeoProvider`.

Uses Places Autocomplete, Place Details (geocoding) and the Distance Matrix API.
"""
from __future__ import annotations

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.maps.base import GeoPoint, GeoProvider, PlaceSuggestion

logger = get_logger(__name__)


class GoogleGeoProvider(GeoProvider):
    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def autocomplete(self, query: str) -> list[PlaceSuggestion]:
        data = await self._get(
            "https://maps.googleapis.com/maps/api/place/autocomplete/json",
            {"input": query, "components": "country:gh", "key": self._key},
        )
        suggestions: list[PlaceSuggestion] = []
        for item in data.get("predictions", []):
            fmt = item.get("structured_formatting", {})
            suggestions.append(
                PlaceSuggestion(
                    place_id=item["place_id"],
                    title=fmt.get("main_text", item.get("description", "")),
                    subtitle=fmt.get("secondary_text", ""),
                )
            )
        return suggestions

    async def resolve(self, place_id: str) -> GeoPoint:
        data = await self._get(
            "https://maps.googleapis.com/maps/api/place/details/json",
            {"place_id": place_id, "fields": "geometry,formatted_address", "key": self._key},
        )
        result = data.get("result", {})
        location = result.get("geometry", {}).get("location", {})
        if not location:
            raise ProviderError("Could not resolve place location.")
        return GeoPoint(
            lat=location["lat"],
            lng=location["lng"],
            address=result.get("formatted_address", ""),
        )

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        data = await self._get(
            "https://maps.googleapis.com/maps/api/distancematrix/json",
            {
                "origins": f"{origin.lat},{origin.lng}",
                "destinations": f"{destination.lat},{destination.lng}",
                "key": self._key,
            },
        )
        try:
            meters = data["rows"][0]["elements"][0]["distance"]["value"]
        except (KeyError, IndexError) as exc:
            raise ProviderError("Distance matrix returned no route.") from exc
        return round(meters / 1000, 2)

    async def _get(self, url: str, params: dict[str, str]) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.error("google_maps_error", url=url, error=str(exc))
            raise ProviderError("Maps provider request failed.") from exc
