"""HTTP routes for the places module."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.core.deps import GeoProviderDep
from app.core.security import CurrentUserId, DbSession
from app.modules.places.repository import SavedPlaceRepository
from app.modules.places.schemas import (
    PlaceSuggestionRead,
    ResolvedPlaceRead,
    RouteRead,
    SavedPlaceCreate,
    SavedPlaceRead,
)
from app.modules.places.service import PlaceService

router = APIRouter(prefix="/places", tags=["places"])


def get_place_service(session: DbSession, geo: GeoProviderDep) -> PlaceService:
    return PlaceService(repository=SavedPlaceRepository(session), geo=geo)


PlaceServiceDep = Annotated[PlaceService, Depends(get_place_service)]


@router.get("/autocomplete", response_model=list[PlaceSuggestionRead])
async def autocomplete(
    service: PlaceServiceDep,
    q: Annotated[str, Query(min_length=1, max_length=120)] = "",
) -> list[PlaceSuggestionRead]:
    return await service.autocomplete(q)


@router.get("/resolve", response_model=ResolvedPlaceRead)
async def resolve(
    service: PlaceServiceDep,
    place_id: Annotated[str, Query(min_length=1)],
) -> ResolvedPlaceRead:
    return await service.resolve(place_id)


@router.get("/route", response_model=RouteRead)
async def route(
    service: PlaceServiceDep,
    origin_lat: Annotated[float, Query(ge=-90, le=90)],
    origin_lng: Annotated[float, Query(ge=-180, le=180)],
    dest_lat: Annotated[float, Query(ge=-90, le=90)],
    dest_lng: Annotated[float, Query(ge=-180, le=180)],
) -> RouteRead:
    return await service.route(origin_lat, origin_lng, dest_lat, dest_lng)


@router.get("", response_model=list[SavedPlaceRead])
async def list_saved(user_id: CurrentUserId, service: PlaceServiceDep) -> list[SavedPlaceRead]:
    places = await service.list_saved(user_id)
    return [SavedPlaceRead.model_validate(p) for p in places]


@router.post("", response_model=SavedPlaceRead, status_code=status.HTTP_201_CREATED)
async def create_saved(
    payload: SavedPlaceCreate, user_id: CurrentUserId, service: PlaceServiceDep
) -> SavedPlaceRead:
    place = await service.create(user_id, payload)
    return SavedPlaceRead.model_validate(place)
