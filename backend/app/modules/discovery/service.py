"""Discovery orchestration — turns cross-store rows into search results."""
from __future__ import annotations

from sqlalchemy import Row

from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import ItemSearchResult
from app.modules.enums import StoreCategory


class DiscoveryService:
    def __init__(self, *, discovery: DiscoveryRepository) -> None:
        self._discovery = discovery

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

    @staticmethod
    def _to_result(row: Row) -> ItemSearchResult:
        item = row[0]
        return ItemSearchResult(
            id=item.id,
            store_id=item.store_id,
            store_name=row.store_name,
            name=item.name,
            description=item.description,
            price=item.price,
            photo_path=item.photo_path,
            category=item.category,
        )
