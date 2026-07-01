"""Business logic for places — autocomplete (via geo provider) and saved places."""
from __future__ import annotations

import uuid

from app.modules.places.models import SavedPlace
from app.modules.places.repository import SavedPlaceRepository
from app.modules.places.schemas import (
    PlaceSuggestionRead,
    ResolvedPlaceRead,
    SavedPlaceCreate,
)
from app.providers.maps.base import GeoProvider


class PlaceService:
    def __init__(self, *, repository: SavedPlaceRepository, geo: GeoProvider) -> None:
        self._repository = repository
        self._geo = geo

    async def autocomplete(self, query: str) -> list[PlaceSuggestionRead]:
        results = await self._geo.autocomplete(query)
        return [
            PlaceSuggestionRead(place_id=r.place_id, title=r.title, subtitle=r.subtitle)
            for r in results
        ]

    async def resolve(self, place_id: str) -> ResolvedPlaceRead:
        point = await self._geo.resolve(place_id)
        return ResolvedPlaceRead(address=point.address, lat=point.lat, lng=point.lng)

    async def list_saved(self, user_id: uuid.UUID) -> list[SavedPlace]:
        return await self._repository.list_for_user(user_id)

    async def create(self, user_id: uuid.UUID, payload: SavedPlaceCreate) -> SavedPlace:
        place = SavedPlace(user_id=user_id, **payload.model_dump())
        return await self._repository.add(place)
