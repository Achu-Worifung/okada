"""Data access for stores and their catalog items."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.core.repository import BaseRepository
from app.modules.enums import StoreCategory

# The module, not the function: see the note on the same import in models.py.
from app.modules.stores import hours as opening_hours
from app.modules.stores.models import (
    Store,
    StoreAttribute,
    StoreAttributeGroup,
    StoreItem,
    StoreItemImageSet,
    StoreItemVariant,
    StoreOpeningHours,
)
from app.providers.maps.base import GeoPoint, haversine_km


def open_now_clause(moment: datetime | None = None) -> ColumnElement[bool]:
    """SQL for "this store is taking orders at ``moment``".

    The row-by-row twin of :pyattr:`~app.modules.stores.models.Store.is_open_now`,
    kept in SQL because browse and search page over stores and cannot afford to
    load every one of them to ask. The two must agree; the tests hold them to
    it.

    Suspension is left out on purpose, as it is in the model property — callers
    already add their own ``is_suspended`` filter.
    """
    moment = moment or opening_hours.local_now()
    minute_of_day = moment.hour * 60 + moment.minute
    return and_(
        Store.is_open.is_(True),
        or_(Store.closed_until.is_(None), Store.closed_until <= moment),
        or_(
            Store.hours_enabled.is_(False),
            exists().where(
                StoreOpeningHours.store_id == Store.id,
                StoreOpeningHours.weekday == moment.weekday(),
                StoreOpeningHours.opens_at <= minute_of_day,
                StoreOpeningHours.closes_at > minute_of_day,
            ),
        ),
    )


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

    def _open_stmt(
        self,
        *,
        region_id: uuid.UUID | None = None,
        category: StoreCategory | None = None,
    ):
        stmt = (
            select(Store)
            .where(open_now_clause())
            .where(Store.is_suspended.is_(False))
            .where(Store.lat.is_not(None))
            .where(Store.lng.is_not(None))
        )
        if region_id is not None:
            stmt = stmt.where(Store.region_id == region_id)
        if category is not None:
            stmt = stmt.where(Store.category == category)
        return stmt

    async def list_open(
        self,
        *,
        region_id: uuid.UUID | None = None,
        category: StoreCategory | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Store]:
        """Open, deliverable stores for the customer browse screen, newest first."""
        stmt = (
            self._open_stmt(region_id=region_id, category=category)
            .order_by(Store.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_top_rated(self, *, limit: int = 10) -> list[Store]:
        """Open stores with at least one review, best-rated first."""
        stmt = (
            self._open_stmt()
            .where(Store.rating_count > 0)
            .order_by(Store.rating_avg.desc(), Store.rating_count.desc())
            .limit(limit)
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def list_open_near(
        self,
        *,
        lat: float,
        lng: float,
        region_id: uuid.UUID | None = None,
        category: StoreCategory | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Store]:
        """Open, deliverable stores sorted by distance from (lat, lng).

        Distance is computed in Python (Haversine) over the bounded open-store
        set rather than per-store through the geo provider — a store list is
        small, and a provider call per store would be a network fan-out. Good
        enough for "near me" ordering; the delivery fare is still priced exactly
        at checkout.
        """
        result = await self.session.execute(self._open_stmt(
            region_id=region_id, category=category
        ))
        stores = list(result.scalars().all())
        here = GeoPoint(lat, lng, "")
        stores.sort(key=lambda s: haversine_km(here, GeoPoint(s.lat, s.lng, "")))
        return stores[offset : offset + limit]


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

    async def get_full(self, item_id: uuid.UUID) -> StoreItem | None:
        """Re-read an item after a flush, so ids assigned during this request
        (a new image set, a new photo) are present on the returned object."""
        result = await self.session.execute(
            select(StoreItem).where(StoreItem.id == item_id)
        )
        return result.scalar_one_or_none()


class StoreAttributeRepository(BaseRepository[StoreAttribute]):
    model = StoreAttribute

    async def list_for_store(self, store_id: uuid.UUID) -> list[StoreAttribute]:
        result = await self.session.execute(
            select(StoreAttribute)
            .where(StoreAttribute.store_id == store_id)
            .order_by(StoreAttribute.name)
        )
        return list(result.scalars().all())

    async def get_for_store(
        self, attribute_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreAttribute | None:
        result = await self.session.execute(
            select(StoreAttribute).where(
                StoreAttribute.id == attribute_id,
                StoreAttribute.store_id == store_id,
            )
        )
        return result.scalar_one_or_none()

    async def get_by_name(
        self, store_id: uuid.UUID, name: str
    ) -> StoreAttribute | None:
        """Used to turn the unique (store, name) constraint into a clear 409
        before the flush turns it into an opaque integrity error."""
        result = await self.session.execute(
            select(StoreAttribute).where(
                StoreAttribute.store_id == store_id, StoreAttribute.name == name
            )
        )
        return result.scalar_one_or_none()

    async def list_by_ids(
        self, store_id: uuid.UUID, ids: list[uuid.UUID]
    ) -> list[StoreAttribute]:
        if not ids:
            return []
        result = await self.session.execute(
            select(StoreAttribute).where(
                StoreAttribute.store_id == store_id, StoreAttribute.id.in_(ids)
            )
        )
        return list(result.scalars().all())


class StoreAttributeGroupRepository(BaseRepository[StoreAttributeGroup]):
    model = StoreAttributeGroup

    _EAGER = (selectinload(StoreAttributeGroup.attributes),)

    async def list_for_store(self, store_id: uuid.UUID) -> list[StoreAttributeGroup]:
        result = await self.session.execute(
            select(StoreAttributeGroup)
            .where(StoreAttributeGroup.store_id == store_id)
            .options(*self._EAGER)
            .order_by(StoreAttributeGroup.name)
        )
        return list(result.scalars().all())

    async def get_for_store(
        self, group_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreAttributeGroup | None:
        result = await self.session.execute(
            select(StoreAttributeGroup)
            .where(
                StoreAttributeGroup.id == group_id,
                StoreAttributeGroup.store_id == store_id,
            )
            .options(*self._EAGER)
        )
        return result.scalar_one_or_none()

    async def get_by_name(
        self, store_id: uuid.UUID, name: str
    ) -> StoreAttributeGroup | None:
        result = await self.session.execute(
            select(StoreAttributeGroup).where(
                StoreAttributeGroup.store_id == store_id,
                StoreAttributeGroup.name == name,
            )
        )
        return result.scalar_one_or_none()


class StoreItemVariantRepository(BaseRepository[StoreItemVariant]):
    model = StoreItemVariant

    async def get_for_store(
        self, variant_id: uuid.UUID, store_id: uuid.UUID
    ) -> StoreItemVariant | None:
        """A variant, proven to belong to this store via its item.

        Checkout resolves a variant the customer picked; the join is what stops
        one store's order from being priced off another store's row.
        """
        result = await self.session.execute(
            select(StoreItemVariant)
            .join(StoreItem, StoreItem.id == StoreItemVariant.item_id)
            .where(
                StoreItemVariant.id == variant_id, StoreItem.store_id == store_id
            )
        )
        return result.scalar_one_or_none()

    async def list_low_stock(
        self, store_id: uuid.UUID, *, limit: int = 10
    ) -> list[tuple[StoreItem, StoreItemVariant]]:
        """Tracked variants at or below their item's threshold, emptiest first.

        Returns the item alongside the variant because "3 left" means nothing
        without knowing 3 of what.
        """
        result = await self.session.execute(
            select(StoreItem, StoreItemVariant)
            .join(StoreItemVariant, StoreItemVariant.item_id == StoreItem.id)
            .where(
                StoreItem.store_id == store_id,
                StoreItemVariant.is_active.is_(True),
                StoreItemVariant.stock.is_not(None),
                StoreItemVariant.stock <= StoreItem.low_stock_at,
            )
            .order_by(StoreItemVariant.stock)
            .limit(limit)
        )
        return [(item, variant) for item, variant in result.all()]


class StoreItemImageSetRepository(BaseRepository[StoreItemImageSet]):
    model = StoreItemImageSet

    async def get_for_item(
        self, set_id: uuid.UUID, item_id: uuid.UUID
    ) -> StoreItemImageSet | None:
        result = await self.session.execute(
            select(StoreItemImageSet)
            .where(
                StoreItemImageSet.id == set_id,
                StoreItemImageSet.item_id == item_id,
            )
            .options(selectinload(StoreItemImageSet.images))
        )
        return result.scalar_one_or_none()
