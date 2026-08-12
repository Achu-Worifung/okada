"""Data access for store reviews + the rating aggregate recompute."""
from __future__ import annotations

import uuid

from sqlalchemy import Row, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deliveries.models import Delivery
from app.modules.enums import DeliveryStatus, ReviewStatus
from app.modules.orders.models import Order
from app.modules.reviews.models import StoreReview
from app.modules.stores.models import Store
from app.modules.users.models import User


class ReviewRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def latest_delivered_order_id(
        self, customer_id: uuid.UUID, store_id: uuid.UUID
    ) -> uuid.UUID | None:
        """The customer's most recent *delivered* order from this store, if any.

        Delivered-ness is read from the spawned delivery (the order row only
        advances to READY; the rider-driven tail lives on the delivery)."""
        stmt = (
            select(Order.id)
            .join(Delivery, Order.delivery_id == Delivery.id)
            .where(Order.customer_id == customer_id)
            .where(Order.store_id == store_id)
            .where(Delivery.status == DeliveryStatus.DELIVERED)
            .order_by(Order.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def exists_for_order_item(
        self, order_id: uuid.UUID, store_item_id: uuid.UUID | None
    ) -> bool:
        """Whether a review already exists for this (order, item).

        The DB unique constraint can't cover the store-level review because SQL
        treats NULL ``store_item_id`` as distinct, so the guard lives here."""
        stmt = select(StoreReview.id).where(StoreReview.order_id == order_id)
        stmt = stmt.where(
            StoreReview.store_item_id == store_item_id
            if store_item_id is not None
            else StoreReview.store_item_id.is_(None)
        )
        return (await self.session.execute(stmt.limit(1))).scalar_one_or_none() is not None

    async def add(self, review: StoreReview) -> StoreReview:
        self.session.add(review)
        await self.session.flush()
        return review

    async def get(self, review_id: uuid.UUID) -> StoreReview | None:
        return await self.session.get(StoreReview, review_id)

    async def list_published_for_store(
        self, store_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Row]:
        """Published reviews with their author's name/initial, newest first."""
        stmt = (
            select(StoreReview, User.name, User.avatar_initial)
            .join(User, StoreReview.customer_id == User.id)
            .where(StoreReview.store_id == store_id)
            .where(StoreReview.status == ReviewStatus.PUBLISHED)
            .order_by(StoreReview.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list((await self.session.execute(stmt)).all())

    async def list_by_status(
        self, status: ReviewStatus | None, *, limit: int, offset: int
    ) -> list[Row]:
        stmt = select(StoreReview, User.name, User.avatar_initial).join(
            User, StoreReview.customer_id == User.id
        )
        if status is not None:
            stmt = stmt.where(StoreReview.status == status)
        stmt = stmt.order_by(StoreReview.created_at.desc()).limit(limit).offset(offset)
        return list((await self.session.execute(stmt)).all())

    async def recompute_store_aggregate(self, store_id: uuid.UUID) -> None:
        """Recompute a store's rating_avg/rating_count from its published reviews."""
        # Persist any pending review status/rating change first, so the aggregate
        # counts the new state rather than the pre-edit one.
        await self.session.flush()
        stmt = select(
            func.count(StoreReview.id), func.coalesce(func.avg(StoreReview.rating), 0.0)
        ).where(
            StoreReview.store_id == store_id,
            StoreReview.status == ReviewStatus.PUBLISHED,
        )
        count, avg = (await self.session.execute(stmt)).one()
        store = await self.session.get(Store, store_id)
        if store is not None:
            store.rating_count = int(count)
            store.rating_avg = round(float(avg), 2)
