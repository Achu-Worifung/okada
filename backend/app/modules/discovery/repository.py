"""Cross-store read access for discovery (search + item feed).

Kept out of the stores repository because these queries span *all* open stores
rather than one seller's catalog — a different access shape, and one the seller
CRUD paths never need.
"""
from __future__ import annotations

from sqlalchemy import Row, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.enums import StoreCategory
from app.modules.orders.models import OrderItem
from app.modules.stores.models import Store, StoreItem
from app.modules.stores.repository import open_now_clause


class DiscoveryRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def _base_stmt(self, category: StoreCategory | None):
        """Available items in open, deliverable stores — the browseable universe."""
        stmt = (
            select(StoreItem, Store.name.label("store_name"))
            .join(Store, StoreItem.store_id == Store.id)
            .where(open_now_clause())
            .where(Store.is_suspended.is_(False))
            .where(Store.lat.is_not(None))
            .where(Store.lng.is_not(None))
            .where(StoreItem.is_available.is_(True))
        )
        if category is not None:
            # An item inherits the store's category when it sets none of its own.
            stmt = stmt.where(
                or_(
                    StoreItem.category == category,
                    (StoreItem.category.is_(None)) & (Store.category == category),
                )
            )
        return stmt

    async def search_items(
        self,
        query: str,
        *,
        category: StoreCategory | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[Row]:
        """Items whose name or description matches ``query`` (case-insensitive)."""
        like = f"%{query}%"
        stmt = (
            self._base_stmt(category)
            .where(
                or_(
                    StoreItem.name.ilike(like),
                    StoreItem.description.ilike(like),
                )
            )
            .order_by(StoreItem.name)
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.all())

    async def feed_items(
        self,
        *,
        category: StoreCategory | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[Row]:
        """A cross-store item feed, newest first — the browse-without-searching view."""
        stmt = (
            self._base_stmt(category)
            .order_by(StoreItem.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.all())

    async def popular_items(self, *, limit: int = 10) -> list[Row]:
        """Available items ranked by how many times they've been ordered."""
        stmt = (
            select(StoreItem, Store.name.label("store_name"))
            .join(Store, StoreItem.store_id == Store.id)
            .join(OrderItem, OrderItem.store_item_id == StoreItem.id)
            .where(open_now_clause())
            .where(Store.is_suspended.is_(False))
            .where(Store.lat.is_not(None))
            .where(Store.lng.is_not(None))
            .where(StoreItem.is_available.is_(True))
            .group_by(StoreItem.id, Store.name)
            .order_by(desc(func.count(OrderItem.id)))
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.all())
