"""Schemas for store reviews."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.enums import ReviewStatus

# Why a customer can't review right now. Machine codes, not sentences: the
# apps phrase this in their own voice, and the mobile copy is deliberately
# different from the dashboard's.
ReviewBlockReason = Literal["no_delivered_order", "already_reviewed"]


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)
    # Optional: rate a specific item rather than the store as a whole.
    store_item_id: uuid.UUID | None = None


class ReviewRead(BaseModel):
    id: uuid.UUID
    store_id: uuid.UUID
    store_item_id: uuid.UUID | None
    rating: int
    comment: str | None
    author_name: str
    author_initial: str | None
    status: ReviewStatus
    created_at: datetime


class ReviewEligibilityRead(BaseModel):
    """Whether this customer may review this store, and why not.

    The rule has always existed — a review needs a delivered order behind it —
    but it only spoke through a 403 on submit, which meant every client had to
    offer the action and then take it back. Asking first is what lets a store
    page show the review affordance only to people who earned it.
    """

    can_review: bool
    reason: ReviewBlockReason | None = None


class StoreRatingRead(BaseModel):
    """A store's aggregate rating — shown on the store card/header."""

    rating_avg: float
    rating_count: int
