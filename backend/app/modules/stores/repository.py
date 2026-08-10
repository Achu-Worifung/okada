"""Data access for stores and their catalog items."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.stores.models import Store, StoreItem


class StoreRepository(BaseRepository[Store]):
    model = Store

    async def get_for_seller(self, seller_id: uuid.UUID) -> Store | None:
        """The one store owned by a seller account (1:1)."""
        result = await self.session.execute(
            select(Store)
            .where(Store.seller_id == seller_id)
            .options(selectinload(Store.items))
        )
        return result.scalar_one_or_none()

    async def get_with_items(self, store_id: uuid.UUID) -> Store | None:
        result = await self.session.execute(
            select(Store)
            .where(Store.id == store_id)
            .options(selectinload(Store.items))
        )
        return result.scalar_one_or_none()

    async def list_open(
        self, *, region_id: uuid.UUID | None = None, limit: int = 50, offset: int = 0
    ) -> list[Store]:
        """Open, deliverable stores for the customer browse screen, newest first."""
        stmt = (
            select(Store)
            .where(Store.is_open.is_(True))
            .where(Store.lat.is_not(None))
            .where(Store.lng.is_not(None))
        )
        if region_id is not None:
            stmt = stmt.where(Store.region_id == region_id)
        stmt = stmt.order_by(Store.created_at.desc()).limit(limit).offset(offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())


class StoreItemRepository(BaseRepository[StoreItem]):
    model = StoreItem

    async def list_for_store(
        self, store_id: uuid.UUID, *, available_only: bool = False
    ) -> list[StoreItem]:
        stmt = select(StoreItem).where(StoreItem.store_id == store_id)
        if available_only:
            stmt = stmt.where(StoreItem.is_available.is_(True))
        stmt = stmt.order_by(StoreItem.created_at)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_for_store(
        self, item_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreItem | None:
        result = await self.session.execute(
            select(StoreItem).where(
                StoreItem.id == item_id, StoreItem.store_id == store_id
            )
        )
        return result.scalar_one_or_none()
