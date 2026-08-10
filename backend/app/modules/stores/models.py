"""Store + catalog ORM models.

A :class:`Store` belongs 1:1 to a :class:`~app.modules.sellers.models.SellerAccount`
and holds the pickup location an order's delivery is dispatched from. Its
:class:`StoreItem` rows are the catalog customers browse and order.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Store(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "stores"

    seller_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("seller_accounts.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Pickup location an order's delivery starts from. Nullable until the seller
    # fills it in from the dashboard — a store cannot open (or take orders)
    # without it, so :pyattr:`is_deliverable` gates that.
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # The service area this store sits in, so customer browse can be scoped by
    # region the way rider onboarding is. Optional.
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # A seller toggles this to start/stop appearing to customers. Only meaningful
    # once the store is deliverable (has a pickup location).
    is_open: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    items: Mapped[list[StoreItem]] = relationship(
        back_populates="store",
        cascade="all, delete-orphan",
        order_by="StoreItem.created_at",
    )

    @property
    def is_deliverable(self) -> bool:
        """Whether the store has a pickup location an order can be dispatched from."""
        return self.address is not None and self.lat is not None and self.lng is not None


class StoreItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One catalog entry a customer can add to a cart and order."""

    __tablename__ = "store_items"

    store_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE"), index=True, nullable=False
    )

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Price in GH₵. Float to match the rest of the money in this codebase.
    price: Mapped[float] = mapped_column(Float, nullable=False)
    photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # A seller can hide an item without deleting it (out of stock today).
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    store: Mapped[Store] = relationship(back_populates="items")
