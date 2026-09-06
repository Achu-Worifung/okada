"""GhanaPostGPS digital addresses — the format, without the endpoint.

``GA-183-9812`` is how Ghanaians actually give an address. It is a national
scheme covering every 5m square in the country, and neither Google nor Photon
resolves one — so understanding the format is a genuine Ghana-specific edge, of
the kind risk B2 says we need against Onfleet and Shipday.

**There is no official public API.** Ghana Post never published one; what exists
is reverse-engineered clients and community resolvers. So this ships the
detection, the interface and the caching, and *no default endpoint*: a
deployment configures a resolver it has chosen and trusts, or the step is
skipped and free-text search handles the query. Wiring somebody else's
unofficial endpoint in by default would put an outage we cannot fix, and a
dependency we have no agreement for, on the critical path of every delivery.

Every hit is cached permanently upstream of here: a digital address maps to a
fixed 5m square, so unlike a business name it can never go stale.
"""
from __future__ import annotations

import httpx

from app.core.logging import get_logger
from app.providers.maps.base import PlaceSuggestion

logger = get_logger(__name__)


class HttpDigitalAddressResolver:
    """Resolves a code through a configured endpoint.

    Expects JSON carrying a latitude and a longitude under any of the obvious
    spellings — resolvers disagree, and being liberal here costs one lookup
    table against being unable to use whichever one a deployment picked.
    """

    def __init__(self, url: str, *, timeout_s: float = 5.0) -> None:
        self._url = url
        self._timeout = timeout_s

    async def resolve(self, code: str) -> PlaceSuggestion | None:
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                response = await client.get(self._url, params={"address": code})
                response.raise_for_status()
                data = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # None, never an exception. An unresolvable code is usually a
            # mistyped one, and the cascade's answer to that is to carry on to
            # free-text search — not to fail somebody's booking because an
            # unofficial third-party resolver was having a bad minute.
            logger.info("ghanapost_resolve_failed", error=str(exc))
            return None

        point = _coordinates(data)
        if point is None:
            logger.info("ghanapost_no_coordinates")
            return None
        lat, lng = point
        address = str(
            data.get("formatted_address")
            or data.get("address")
            or data.get("Area")
            or code
        )
        return PlaceSuggestion(
            place_id=f"osm:{lat},{lng}:{address}",
            title=code.upper(),
            subtitle=address,
        )


def _coordinates(data: object) -> tuple[float, float] | None:
    """Latitude and longitude out of whatever shape the resolver returned."""
    if not isinstance(data, dict):
        return None
    # Some resolvers wrap the answer; unwrap one level before giving up.
    for key in ("data", "result", "results"):
        inner = data.get(key)
        if isinstance(inner, list) and inner:
            inner = inner[0]
        if isinstance(inner, dict):
            found = _coordinates(inner)
            if found is not None:
                return found

    for lat_key, lng_key in (
        ("lat", "lng"),
        ("lat", "long"),
        ("latitude", "longitude"),
        ("Latitude", "Longitude"),
        ("CenterLatitude", "CenterLongitude"),
    ):
        lat, lng = data.get(lat_key), data.get(lng_key)
        if lat is None or lng is None:
            continue
        try:
            return float(lat), float(lng)
        except (TypeError, ValueError):
            continue
    return None
