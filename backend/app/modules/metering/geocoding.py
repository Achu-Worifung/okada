"""Database-backed steps of the geocode cascade.

The two free steps that need a session: a fleet's own address book, and the
cache of what it has already paid to look up. Both are tenant-scoped by the
request, so neither needs to mention a tenant — and neither can reach another
fleet's addresses even by mistake.
"""
from __future__ import annotations

import hashlib
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger
from app.modules.metering.models import GeocodeCache
from app.modules.places.models import SavedPlace
from app.providers.maps.base import PlaceSuggestion

logger = get_logger(__name__)

_WHITESPACE = re.compile(r"\s+")

#: How many saved places a search returns before we stop bothering.
_BOOK_LIMIT = 5


def normalise(query: str) -> str:
    """One spelling for one address.

    "Osu Oxford St", " osu  oxford st " and "OSU OXFORD ST" are the same place,
    and paying to geocode each of them separately is exactly the waste this
    whole file exists to stop.
    """
    return _WHITESPACE.sub(" ", query.strip().lower())


def query_hash(query: str) -> str:
    return hashlib.sha256(normalise(query).encode()).hexdigest()


def _place_id(lat: float, lng: float, address: str) -> str:
    """A suggestion id in Photon's own format.

    Deliberately the same shape ``PhotonGeoProvider`` mints, so
    ``CascadeGeoProvider.resolve`` can hand any suggestion — cached, saved or
    freshly geocoded — straight to Photon's local parser. Minting our own format
    would mean a second resolve path and a way for the two to disagree.
    """
    return f"osm:{lat},{lng}:{address}"


class SavedPlaceLookup:
    """The fleet's own address book.

    ``saved_places`` is per-user, and the console books jobs as the fleet's
    service account — so that user's saved places *are* the fleet's address
    book. Reusing the existing table rather than adding one is the whole reason
    this step costs nothing to build as well as nothing to run.
    """

    def __init__(self, session: AsyncSession, user_id=None) -> None:
        self._session = session
        self._user_id = user_id

    async def search(self, query: str) -> list[PlaceSuggestion]:
        needle = f"%{normalise(query)}%"
        stmt = select(SavedPlace).where(
            SavedPlace.label.ilike(needle) | SavedPlace.address.ilike(needle)
        )
        if self._user_id is not None:
            stmt = stmt.where(SavedPlace.user_id == self._user_id)
        rows = await self._session.execute(stmt.limit(_BOOK_LIMIT))
        return [
            PlaceSuggestion(
                place_id=_place_id(p.lat, p.lng, p.address),
                title=p.label,
                subtitle=p.address,
            )
            for p in rows.scalars().all()
        ]


class GeocodeCacheStore:
    """Addresses this fleet has already paid to resolve, once."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, query: str) -> PlaceSuggestion | None:
        row = await self._row(query)
        if row is None:
            return None
        # Counted rather than merely read, so "which addresses is this fleet
        # actually saving us money on" is answerable — and so a cache that has
        # stopped working shows up as flat hit counts rather than as a bill.
        row.hits += 1
        row.last_used_at = datetime.now(UTC)
        return PlaceSuggestion(
            place_id=_place_id(row.lat, row.lng, row.formatted_address),
            title=row.formatted_address,
            subtitle=row.query,
        )

    async def put(
        self,
        query: str,
        suggestion: PlaceSuggestion,
        *,
        source: str,
        confidence: float,
    ) -> None:
        point = _parse_place_id(suggestion.place_id)
        if point is None:
            # A provider whose ids are opaque handles (Google's are) cannot be
            # cached this way, and silently storing a broken row would be worse
            # than not caching: every later hit would resolve to nothing.
            return
        lat, lng, address = point
        if await self._row(query) is not None:
            return
        try:
            async with self._session.begin_nested():
                self._session.add(
                    GeocodeCache(
                        query_hash=query_hash(query),
                        query=query[:255],
                        lat=lat,
                        lng=lng,
                        formatted_address=address[:255] or suggestion.title[:255],
                        confidence=confidence,
                        source=source,
                    )
                )
        except IntegrityError:
            # Two requests geocoded the same new address at once. One of them
            # won, which is the outcome we wanted; a savepoint keeps the loser's
            # actual work — somebody's booking — intact.
            logger.info("geocode_cache_race", source=source)

    async def _row(self, query: str) -> GeocodeCache | None:
        found = await self._session.execute(
            select(GeocodeCache).where(GeocodeCache.query_hash == query_hash(query))
        )
        return found.scalar_one_or_none()


def _parse_place_id(place_id: str) -> tuple[float, float, str] | None:
    if not place_id.startswith("osm:"):
        return None
    try:
        coords, address = place_id[4:].split(":", 1)
        lat_raw, lng_raw = coords.split(",")
        return float(lat_raw), float(lng_raw), address
    except ValueError:
        return None
