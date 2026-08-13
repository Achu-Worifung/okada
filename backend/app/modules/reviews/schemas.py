"""Schemas for store reviews."""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.enums import ReviewStatus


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


class StoreRatingRead(BaseModel):
    """A store's aggregate rating — shown on the store card/header."""

    rating_avg: float
    rating_count: int
