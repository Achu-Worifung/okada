"""HTTP routes for store reviews — customer create/list + admin moderation."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.deps import PaginationDep
from app.core.security import CurrentUserId, DbSession
from app.modules.enums import ReviewStatus
from app.modules.reviews.repository import ReviewRepository
from app.modules.reviews.schemas import (
    ReviewCreate,
    ReviewEligibilityRead,
    ReviewRead,
)
from app.modules.reviews.service import ReviewService
from app.modules.stores.repository import StoreRepository
from app.modules.verification.deps import AdminGuard


def get_review_service(session: DbSession) -> ReviewService:
    return ReviewService(
        reviews=ReviewRepository(session), stores=StoreRepository(session)
    )


ReviewServiceDep = Annotated[ReviewService, Depends(get_review_service)]

# --- Customer-facing (nested under /stores) -------------------------------

router = APIRouter(prefix="/stores", tags=["reviews"])


@router.get("/{store_id}/reviews", response_model=list[ReviewRead])
async def list_reviews(
    store_id: uuid.UUID,
    _user_id: CurrentUserId,
    service: ReviewServiceDep,
    pagination: PaginationDep,
) -> list[ReviewRead]:
    """Published reviews for a store, newest first."""
    return await service.list_for_store(
        store_id, limit=pagination.limit, offset=pagination.offset
    )


@router.get("/{store_id}/reviews/eligibility", response_model=ReviewEligibilityRead)
async def review_eligibility(
    store_id: uuid.UUID,
    user_id: CurrentUserId,
    service: ReviewServiceDep,
    store_item_id: uuid.UUID | None = None,
) -> ReviewEligibilityRead:
    """Whether the caller may review this store, and why not.

    Cheap enough to ask on the store page: it is what lets a client show the
    review action only to customers who have actually received an order,
    instead of offering it to everyone and answering with a 403.
    """
    return await service.eligibility(
        user_id, store_id, store_item_id=store_item_id
    )


@router.post(
    "/{store_id}/reviews",
    response_model=ReviewRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_review(
    store_id: uuid.UUID,
    payload: ReviewCreate,
    user_id: CurrentUserId,
    service: ReviewServiceDep,
) -> ReviewRead:
    """Leave a review — allowed once you've received an order from this store."""
    return await service.create(user_id, store_id, payload)


# --- Admin moderation (X-Admin-Key) ---------------------------------------

admin_router = APIRouter(
    prefix="/admin/reviews", tags=["reviews-admin"], dependencies=[AdminGuard]
)


@admin_router.get("", response_model=list[ReviewRead])
async def list_reviews_for_moderation(
    service: ReviewServiceDep,
    pagination: PaginationDep,
    review_status: ReviewStatus | None = None,
) -> list[ReviewRead]:
    return await service.list_for_moderation(
        review_status, limit=pagination.limit, offset=pagination.offset
    )


@admin_router.post("/{review_id}/moderate", response_model=ReviewRead)
async def moderate_review(
    review_id: uuid.UUID,
    review_status: ReviewStatus,
    service: ReviewServiceDep,
) -> ReviewRead:
    """Publish or reject a review (recomputes the store's aggregate)."""
    return await service.moderate(review_id, review_status)
