"""Discovery orchestration — turns cross-store rows into search results."""
from __future__ import annotations

from sqlalchemy import Row

from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import (
    ItemSearchResult,
    RecommendationsRead,
    RecommendedStore,
)
from app.modules.enums import StoreCategory
from app.modules.stores.models import Store
from app.modules.stores.repository import StoreRepository


class DiscoveryService:
    def __init__(
        self, *, discovery: DiscoveryRepository, stores: StoreRepository
    ) -> None:
        self._discovery = discovery
        self._stores = stores

    async def search_items(
        self,
        query: str,
        *,
        category: StoreCategory | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[ItemSearchResult]:
        query = query.strip()
        if not query:
            return []
        rows = await self._discovery.search_items(
            query, category=category, limit=limit, offset=offset
        )
        return [self._to_result(r) for r in rows]

    async def feed_items(
        self,
        *,
        category: StoreCategory | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[ItemSearchResult]:
        rows = await self._discovery.feed_items(
            category=category, limit=limit, offset=offset
        )
        return [self._to_result(r) for r in rows]

    async def recommendations(
        self, *, lat: float | None = None, lng: float | None = None
    ) -> RecommendationsRead:
        """Heuristic rails from existing data — no embeddings, no new infra."""
        popular = await self._discovery.popular_items(limit=10)
        top_rated = await self._stores.list_top_rated(limit=10)
        near = (
            await self._stores.list_open_near(lat=lat, lng=lng, limit=10)
            if lat is not None and lng is not None
            else []
        )
        return RecommendationsRead(
            popular_items=[self._to_result(r) for r in popular],
            top_rated_stores=[self._to_store(s) for s in top_rated],
            near_you=[self._to_store(s) for s in near],
        )

    @staticmethod
    def _to_store(store: Store) -> RecommendedStore:
        return RecommendedStore(
            id=store.id,
            name=store.name,
            category=store.category,
            rating_avg=store.rating_avg,
            rating_count=store.rating_count,
        )

    @staticmethod
    def _to_result(row: Row) -> ItemSearchResult:
        item = row[0]
        return ItemSearchResult(
            id=item.id,
            store_id=item.store_id,
            store_name=row.store_name,
            name=item.name,
            description=item.description,
            price=item.display_price,
            price_varies=item.price_varies,
            photo_path=item.photo_path,
            category=item.category,
        )
