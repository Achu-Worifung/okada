"""Google Maps Platform implementation of :class:`GeoProvider`.

Uses Places Autocomplete, Place Details (geocoding) and the Distance Matrix API.
"""
from __future__ import annotations

import asyncio

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.maps.base import GeoPoint, GeoProvider, PlaceSuggestion, haversine_km

logger = get_logger(__name__)

# Distance Matrix caps origins/destinations at 25 each per request.
_MAX_DESTINATIONS_PER_REQUEST = 25


class GoogleGeoProvider(GeoProvider):
    def __init__(
        self,
        api_key: str,
        *,
        country_code: str | None = None,
        bias: tuple[float, float] | None = None,
    ) -> None:
        self._key = api_key
        # ISO 3166-1 alpha-2 to restrict results to; None searches worldwide.
        self._country_code = country_code.lower() if country_code else None
        # Optional (lat, lng) centre that pulls nearby results up the ranking.
        self._bias = bias

    async def autocomplete(
        self, query: str, *, near: GeoPoint | None = None
    ) -> list[PlaceSuggestion]:
        params = {"input": query, "key": self._key}
        if self._country_code is not None:
            params["components"] = f"country:{self._country_code}"
        # Where the sender is beats the configured centre.
        bias = (near.lat, near.lng) if near is not None else self._bias
        if bias is not None:
            # A radius-less point bias: prefer results near here, don't exclude
            # anything further out.
            params["locationbias"] = f"point:{bias[0]},{bias[1]}"
        data = await self._get(
            "https://maps.googleapis.com/maps/api/place/autocomplete/json", params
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

    async def distance_km_many(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[float]:
        if not destinations:
            return []
        chunks = [
            destinations[i : i + _MAX_DESTINATIONS_PER_REQUEST]
            for i in range(0, len(destinations), _MAX_DESTINATIONS_PER_REQUEST)
        ]
        results = await asyncio.gather(*(self._distance_matrix_chunk(origin, c) for c in chunks))
        return [d for chunk_result in results for d in chunk_result]

    async def _distance_matrix_chunk(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[float]:
        try:
            data = await self._get(
                "https://maps.googleapis.com/maps/api/distancematrix/json",
                {
                    "origins": f"{origin.lat},{origin.lng}",
                    "destinations": "|".join(f"{d.lat},{d.lng}" for d in destinations),
                    "key": self._key,
                },
            )
            elements = data["rows"][0]["elements"]
        except (ProviderError, KeyError, IndexError):
            logger.warning("distance_matrix_unavailable_falling_back_to_haversine")
            return [round(haversine_km(origin, d), 2) for d in destinations]

        results: list[float] = []
        for element, dest in zip(elements, destinations, strict=True):
            if element.get("status") == "OK":
                results.append(round(element["distance"]["value"] / 1000, 2))
            else:
                results.append(round(haversine_km(origin, dest), 2))
        return results

    async def route(self, origin: GeoPoint, destination: GeoPoint) -> list[GeoPoint]:
        data = await self._get(
            "https://maps.googleapis.com/maps/api/directions/json",
            {
                "origin": f"{origin.lat},{origin.lng}",
                "destination": f"{destination.lat},{destination.lng}",
                "mode": "driving",
                "key": self._key,
            },
        )
        try:
            encoded = data["routes"][0]["overview_polyline"]["points"]
        except (KeyError, IndexError):
            logger.warning("google_directions_no_route")
            return [origin, destination]
        points = [GeoPoint(lat=lat, lng=lng, address="") for lat, lng in _decode_polyline(encoded)]
        return points or [origin, destination]

    async def travel_time_minutes(self, origin: GeoPoint, destination: GeoPoint) -> float:
        try:
            data = await self._get(
                "https://maps.googleapis.com/maps/api/directions/json",
                {
                    "origin": f"{origin.lat},{origin.lng}",
                    "destination": f"{destination.lat},{destination.lng}",
                    "mode": "driving",
                    # departure_time=now makes Google return live duration_in_traffic.
                    "departure_time": "now",
                    "key": self._key,
                },
            )
            leg = data["routes"][0]["legs"][0]
            # Prefer the traffic-adjusted duration; fall back to free-flow.
            seconds = (leg.get("duration_in_traffic") or leg["duration"])["value"]
        except (ProviderError, KeyError, IndexError, TypeError):
            # Same contract as every other method here: never propagate a
            # provider outage to the caller, fall back to a straight-line
            # estimate so an ETA is always available.
            logger.warning("google_directions_no_duration")
            return round(max(1.0, haversine_km(origin, destination) / 25.0 * 60), 1)
        return round(max(1.0, seconds / 60), 1)

    async def _get(self, url: str, params: dict[str, str]) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.error("google_maps_error", url=url, error=str(exc))
            raise ProviderError("Maps provider request failed.") from exc


def _decode_polyline(encoded: str) -> list[tuple[float, float]]:
    """Decode a Google 'encoded polyline' string to (lat, lng) pairs.

    See developers.google.com/maps/documentation/utilities/polylinealgorithm.
    """
    points: list[tuple[float, float]] = []
    index = lat = lng = 0
    length = len(encoded)
    while index < length:
        for is_lat in (True, False):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            delta = ~(result >> 1) if result & 1 else result >> 1
            if is_lat:
                lat += delta
            else:
                lng += delta
        points.append((lat / 1e5, lng / 1e5))
    return points
