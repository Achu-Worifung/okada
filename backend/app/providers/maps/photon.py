"""Free OpenStreetMap implementation of :class:`GeoProvider` — no API key.

Uses Photon (photon.komoot.io) for place autocomplete + geocoding and the
public OSRM demo server for road distance, falling back to haversine when the
router is unavailable. Suitable for development and low-volume traffic; set
``GOOGLE_MAPS_API_KEY`` to switch to Google for production.
"""
from __future__ import annotations

import httpx

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.maps.base import GeoPoint, GeoProvider, PlaceSuggestion, haversine_km

logger = get_logger(__name__)

# Photon has no separate "place details" lookup, so suggestions carry their
# coordinates inside the place_id: "osm:<lat>,<lng>:<address>".
_PLACE_ID_PREFIX = "osm:"

# Suggestions shown per search.
_LIMIT = 8

# Photon rejects generic client user agents (403), so identify the app.
_HEADERS = {"User-Agent": "soma-delivery/0.1 (development)"}


class PhotonGeoProvider(GeoProvider):
    def __init__(
        self,
        *,
        country_code: str | None = None,
        bias: tuple[float, float] | None = None,
    ) -> None:
        # ISO 3166-1 alpha-2 to restrict results to; None searches worldwide.
        self._country_code = country_code.lower() if country_code else None
        # Optional (lat, lng) centre that pulls nearby results up the ranking.
        self._bias = bias

    async def autocomplete(
        self, query: str, *, near: GeoPoint | None = None
    ) -> list[PlaceSuggestion]:
        q = query.strip()
        if not q:
            return []
        # Photon has no country parameter — it is filtered from the response
        # below — so over-fetch when restricted, or the whole page can be
        # foreign matches that filter down to nothing.
        limit = _LIMIT if self._country_code is None else _LIMIT * 4
        params = {"q": q, "limit": str(limit), "lang": "en"}
        # Where the sender is beats the configured centre; without either,
        # Photon ranks globally and "town hall" answers with another continent.
        bias = (near.lat, near.lng) if near is not None else self._bias
        if bias is not None:
            bias_lat, bias_lng = bias
            params["lat"], params["lon"] = f"{bias_lat:.6f}", f"{bias_lng:.6f}"
        data = await self._get("https://photon.komoot.io/api/", params)
        suggestions: list[PlaceSuggestion] = []
        for feature in data.get("features", []):
            props = feature.get("properties", {})
            if self._country_code is not None:
                code = (props.get("countrycode") or "").lower()
                if code != self._country_code:
                    continue
            coords = feature.get("geometry", {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            lng, lat = float(coords[0]), float(coords[1])

            # Photon returns the house number as its own property, so titling a
            # result by name-or-street silently drops it — and "West Jasper
            # Butte Drive" sends a rider to the street rather than the door.
            name, street = props.get("name"), props.get("street")
            number = props.get("housenumber")
            if name:
                title = name
            elif street:
                title = f"{number} {street}" if number else street
            else:
                title = q

            detail_parts: list[str] = []
            for key in ("street", "district", "city", "state"):
                value = props.get(key)
                if not value or value == title or value in detail_parts:
                    continue
                # The street already reads in the title when it formed one; the
                # equality check above misses it once a number is prepended.
                if key == "street" and not name:
                    continue
                detail_parts.append(value)
            # The country disambiguates results now that search is worldwide, so
            # it is the subtitle when nothing more specific is available.
            subtitle = ", ".join(detail_parts) or props.get("country", "")
            address = ", ".join([title, *detail_parts])

            suggestions.append(
                PlaceSuggestion(
                    place_id=f"{_PLACE_ID_PREFIX}{lat:.6f},{lng:.6f}:{address}",
                    title=title,
                    subtitle=subtitle,
                )
            )
            if len(suggestions) == _LIMIT:
                break
        return suggestions

    async def resolve(self, place_id: str) -> GeoPoint:
        if not place_id.startswith(_PLACE_ID_PREFIX):
            raise ProviderError("Could not resolve place location.")
        try:
            coords, address = place_id[len(_PLACE_ID_PREFIX):].split(":", 1)
            lat_raw, lng_raw = coords.split(",")
            return GeoPoint(lat=float(lat_raw), lng=float(lng_raw), address=address)
        except ValueError as exc:
            raise ProviderError("Could not resolve place location.") from exc

    async def distance_km(self, origin: GeoPoint, destination: GeoPoint) -> float:
        try:
            data = await self._get(
                "https://router.project-osrm.org/route/v1/driving/"
                f"{origin.lng},{origin.lat};{destination.lng},{destination.lat}",
                {"overview": "false"},
            )
            meters = data["routes"][0]["distance"]
            return round(meters / 1000, 2)
        except (ProviderError, KeyError, IndexError, TypeError):
            logger.warning("osrm_unavailable_falling_back_to_haversine")
            return round(haversine_km(origin, destination), 2)

    async def distance_km_many(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[float]:
        """One OSRM /table request for all destinations, not N /route requests."""
        if not destinations:
            return []
        coords = ";".join(f"{p.lng},{p.lat}" for p in [origin, *destinations])
        dest_indices = ";".join(str(i) for i in range(1, len(destinations) + 1))
        try:
            data = await self._get(
                f"https://router.project-osrm.org/table/v1/driving/{coords}",
                {"sources": "0", "destinations": dest_indices, "annotations": "distance"},
            )
            row = data["distances"][0]
        except (ProviderError, KeyError, IndexError, TypeError):
            logger.warning("osrm_table_unavailable_falling_back_to_haversine")
            return [round(haversine_km(origin, d), 2) for d in destinations]

        return [
            round(meters / 1000, 2) if meters is not None else round(haversine_km(origin, dest), 2)
            for meters, dest in zip(row, destinations, strict=True)
        ]

    async def travel_time_minutes(
        self, origin: GeoPoint, destination: GeoPoint
    ) -> float:
        try:
            data = await self._get(
                "https://router.project-osrm.org/route/v1/driving/"
                f"{origin.lng},{origin.lat};{destination.lng},{destination.lat}",
                {"overview": "false"},
            )
            seconds = data["routes"][0]["duration"]
            return round(max(1.0, seconds / 60), 1)
        except (ProviderError, KeyError, IndexError, TypeError):
            logger.warning("osrm_duration_unavailable_falling_back")
            km = haversine_km(origin, destination)
            return round(max(1.0, km / 25.0 * 60), 1)

    async def route(self, origin: GeoPoint, destination: GeoPoint) -> list[GeoPoint]:
        try:
            data = await self._get(
                "https://router.project-osrm.org/route/v1/driving/"
                f"{origin.lng},{origin.lat};{destination.lng},{destination.lat}",
                {"overview": "full", "geometries": "geojson"},
            )
            # GeoJSON coordinates are [lng, lat] pairs.
            coords = data["routes"][0]["geometry"]["coordinates"]
            points = [GeoPoint(lat=c[1], lng=c[0], address="") for c in coords]
            return points or [origin, destination]
        except (ProviderError, KeyError, IndexError, TypeError):
            logger.warning("osrm_route_unavailable_falling_back_to_straight_line")
            return [origin, destination]

    async def _get(self, url: str, params: dict[str, str]) -> dict:
        try:
            async with httpx.AsyncClient(timeout=10, headers=_HEADERS) as client:
                response = await client.get(url, params=params)
                response.raise_for_status()
                return response.json()
        except httpx.HTTPError as exc:
            logger.error("photon_maps_error", url=url, error=str(exc))
            raise ProviderError("Maps provider request failed.") from exc
