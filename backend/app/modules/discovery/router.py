"""HTTP routes for discovery — search items across every open store, and a feed."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.deps import PaginationDep
from app.core.security import CurrentUserId, DbSession
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import ItemSearchResult, RecommendationsRead
from app.modules.discovery.service import DiscoveryService
from app.modules.enums import StoreCategory
from app.modules.stores.repository import StoreRepository


def get_discovery_service(session: DbSession) -> DiscoveryService:
    return DiscoveryService(
        discovery=DiscoveryRepository(session), stores=StoreRepository(session)
    )


DiscoveryServiceDep = Annotated[DiscoveryService, Depends(get_discovery_service)]

router = APIRouter(prefix="/discovery", tags=["discovery"])


@router.get("/search", response_model=list[ItemSearchResult])
async def search_items(
    _user_id: CurrentUserId,
    service: DiscoveryServiceDep,
    pagination: PaginationDep,
    q: Annotated[str, Query(min_length=1, max_length=120)],
    category: StoreCategory | None = None,
) -> list[ItemSearchResult]:
    """Search catalog items across all open stores by name or description."""
    return await service.search_items(
        q, category=category, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/feed", response_model=list[ItemSearchResult])
async def item_feed(
    _user_id: CurrentUserId,
    service: DiscoveryServiceDep,
    pagination: PaginationDep,
    category: StoreCategory | None = None,
) -> list[ItemSearchResult]:
    """A cross-store item feed — browse individual items without picking a store."""
    return await service.feed_items(
        category=category, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/recommendations", response_model=RecommendationsRead)
async def recommendations(
    _user_id: CurrentUserId,
    service: DiscoveryServiceDep,
    lat: float | None = None,
    lng: float | None = None,
) -> RecommendationsRead:
    """Heuristic home rails: popular items, top-rated stores, and (with a
    location) nearby stores."""
    return await service.recommendations(lat=lat, lng=lng)
