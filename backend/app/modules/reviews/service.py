"""Store review orchestration — eligibility, moderation, aggregate upkeep."""
from __future__ import annotations

import uuid

from sqlalchemy import Row
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.enums import ReviewStatus
from app.modules.reviews.models import StoreReview
from app.modules.reviews.repository import ReviewRepository
from app.modules.reviews.schemas import ReviewCreate, ReviewRead
from app.modules.stores.repository import StoreRepository


class ReviewService:
    def __init__(
        self, *, reviews: ReviewRepository, stores: StoreRepository
    ) -> None:
        self._reviews = reviews
        self._stores = stores

    async def create(
        self, customer_id: uuid.UUID, store_id: uuid.UUID, payload: ReviewCreate
    ) -> ReviewRead:
        store = await self._stores.get(store_id)
        if store is None:
            raise NotFoundError("Store not found.")

        # Only a customer who actually received an order from this store may
        # review it — the delivered order also anchors the anti-duplicate key.
        order_id = await self._reviews.latest_delivered_order_id(customer_id, store_id)
        if order_id is None:
            raise ForbiddenError(
                "You can review a store once you've received an order from it."
            )

        if await self._reviews.exists_for_order_item(order_id, payload.store_item_id):
            raise ConflictError("You've already reviewed this order.")

        review = StoreReview(
            store_id=store_id,
            store_item_id=payload.store_item_id,
            customer_id=customer_id,
            order_id=order_id,
            rating=payload.rating,
            comment=payload.comment,
            status=ReviewStatus.PUBLISHED,
        )
        try:
            await self._reviews.add(review)
        except IntegrityError as exc:
            # The (order_id, store_item_id) uniqueness — a concurrent duplicate.
            raise ConflictError("You've already reviewed this order.") from exc

        await self._reviews.recompute_store_aggregate(store_id)
        return self._to_read(review, store_author=None)

    async def list_for_store(
        self, store_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[ReviewRead]:
        rows = await self._reviews.list_published_for_store(
            store_id, limit=limit, offset=offset
        )
        return [self._row_to_read(r) for r in rows]

    # -- moderation (admin) ----------------------------------------------

    async def list_for_moderation(
        self, status: ReviewStatus | None, *, limit: int, offset: int
    ) -> list[ReviewRead]:
        rows = await self._reviews.list_by_status(status, limit=limit, offset=offset)
        return [self._row_to_read(r) for r in rows]

    async def moderate(
        self, review_id: uuid.UUID, status: ReviewStatus
    ) -> ReviewRead:
        review = await self._reviews.get(review_id)
        if review is None:
            raise NotFoundError("Review not found.")
        review.status = status
        await self._reviews.recompute_store_aggregate(review.store_id)
        return self._to_read(review, store_author=None)

    # -- serialization ----------------------------------------------------

    @staticmethod
    def _row_to_read(row: Row) -> ReviewRead:
        review, name, initial = row[0], row[1], row[2]
        return ReviewService._to_read(review, store_author=(name, initial))

    @staticmethod
    def _to_read(
        review: StoreReview, *, store_author: tuple[str | None, str | None] | None
    ) -> ReviewRead:
        name, initial = store_author if store_author is not None else (None, None)
        return ReviewRead(
            id=review.id,
            store_id=review.store_id,
            store_item_id=review.store_item_id,
            rating=review.rating,
            comment=review.comment,
            author_name=name or "Customer",
            author_initial=initial,
            status=review.status,
            created_at=review.created_at,
        )
