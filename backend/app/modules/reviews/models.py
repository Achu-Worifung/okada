"""Store review ORM model.

A :class:`StoreReview` is a customer's 1–5 star rating (with an optional written
comment) of a store they ordered from. It is tied to the delivered ``order`` that
earns the right to leave it, and optionally to a specific ``store_item``.
"""
from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, SmallInteger, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import ReviewStatus


class StoreReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "store_reviews"
    __table_args__ = (
        # One review per (order, item) — a customer can review each item on an
        # order once (a null store_item_id is the store-level review for it).
        UniqueConstraint("order_id", "store_item_id", name="uq_store_reviews_order_item"),
    )

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )
    store_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("store_items.id", ondelete="SET NULL"), nullable=True
    )
    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id", ondelete="SET NULL"), nullable=True
    )

    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ReviewStatus] = mapped_column(
        str_enum(ReviewStatus, "review_status"),
        default=ReviewStatus.PUBLISHED,
        nullable=False,
    )
