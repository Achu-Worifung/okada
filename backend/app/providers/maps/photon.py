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

# Bias + restrict results to Ghana (bbox = minLon,minLat,maxLon,maxLat).
_GHANA_BBOX = "-3.26,4.73,1.20,11.18"
_ACCRA = ("5.6037", "-0.1870")

# Photon rejects generic client user agents (403), so identify the app.
_HEADERS = {"User-Agent": "soma-delivery/0.1 (development)"}


class PhotonGeoProvider(GeoProvider):
    async def autocomplete(self, query: str) -> list[PlaceSuggestion]:
        q = query.strip()
        if not q:
            return []
        data = await self._get(
            "https://photon.komoot.io/api/",
            {
                "q": q,
                "limit": "8",
                "lang": "en",
                "lat": _ACCRA[0],
                "lon": _ACCRA[1],
                "bbox": _GHANA_BBOX,
            },
        )
        suggestions: list[PlaceSuggestion] = []
        for feature in data.get("features", []):
            props = feature.get("properties", {})
            coords = feature.get("geometry", {}).get("coordinates") or []
            if len(coords) < 2:
                continue
            lng, lat = float(coords[0]), float(coords[1])

            title = props.get("name") or props.get("street") or q
            detail_parts: list[str] = []
            for key in ("street", "district", "city", "state"):
                value = props.get(key)
                if value and value != title and value not in detail_parts:
                    detail_parts.append(value)
            subtitle = ", ".join(detail_parts) or props.get("country", "Ghana")
            address = ", ".join([title, *detail_parts])

            suggestions.append(
                PlaceSuggestion(
                    place_id=f"{_PLACE_ID_PREFIX}{lat:.6f},{lng:.6f}:{address}",
                    title=title,
                    subtitle=subtitle,
                )
            )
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
