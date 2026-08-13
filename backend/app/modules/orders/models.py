"""Order aggregate ORM models — a marketplace order, its line items and timeline.

An order is placed and paid by a customer against a store. Once the seller marks
it ready, it spawns a :class:`~app.modules.deliveries.models.Delivery`
(``delivery_id``) that carries the goods to the customer through the existing
dispatch pipeline — so order tracking reuses live delivery tracking rather than
duplicating it.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utcnow
from app.modules.enums import OrderStatus, PaymentMethod, PaymentStatus


class Order(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "orders"

    customer_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("stores.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # Snapshot of the store's name at order time, so history reads even if the
    # store is later renamed or removed.
    store_name: Mapped[str] = mapped_column(String(120), nullable=False)

    status: Mapped[OrderStatus] = mapped_column(
        str_enum(OrderStatus, "order_status"),
        default=OrderStatus.PLACED,
        index=True,
        nullable=False,
    )

    # Money (GH₵). item_subtotal + delivery_fare = total, all captured at checkout.
    item_subtotal: Mapped[float] = mapped_column(Float, nullable=False)
    delivery_fare: Mapped[float] = mapped_column(Float, nullable=False)
    total: Mapped[float] = mapped_column(Float, nullable=False)

    payment_method: Mapped[PaymentMethod] = mapped_column(
        str_enum(PaymentMethod, "payment_method"), nullable=False
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus, "payment_status"),
        default=PaymentStatus.PENDING,
        nullable=False,
    )

    # Where the order is delivered, and who receives it.
    dropoff_address: Mapped[str] = mapped_column(String(255), nullable=False)
    dropoff_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lng: Mapped[float] = mapped_column(Float, nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # The delivery spawned when the seller marks the order ready. Null until then.
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deliveries.id", ondelete="SET NULL"), index=True, nullable=True
    )

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderItem.created_at",
    )
    events: Mapped[list[OrderEvent]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        order_by="OrderEvent.created_at",
    )
    # Read-only view of the spawned delivery, so the order's effective status can
    # be derived from the live delivery lifecycle without owning it.
    delivery = relationship(
        "Delivery",
        viewonly=True,
        lazy="selectin",
        primaryjoin="Order.delivery_id == Delivery.id",
        foreign_keys="Order.delivery_id",
    )


class OrderItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One line in an order — a snapshot of the catalog item at order time."""

    __tablename__ = "order_items"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The catalog item ordered. SET NULL so the line survives the item's deletion
    # (the name/price snapshot below keeps it readable).
    store_item_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("store_items.id", ondelete="SET NULL"), nullable=True
    )
    # Which combination of the item, when it has any — the large jollof, the
    # black M. Kept so stock can go back on a cancellation and so the seller's
    # best-sellers list can tell two variants of one item apart. SET NULL for
    # the same reason as store_item_id: retiring a variant must not delete the
    # orders that bought it.
    variant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("store_item_variants.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # What that variant meant at order time — {"Size": "M"}. Snapshotted next to
    # the name and price for the same reason: renaming a value later must not
    # change what a delivered order says it was.
    option_values: Mapped[dict[str, str]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    unit_price: Mapped[float] = mapped_column(Float, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)

    order: Mapped[Order] = relationship(back_populates="items")

    @property
    def line_total(self) -> float:
        return round(self.unit_price * self.quantity, 2)


class OrderEvent(UUIDPrimaryKeyMixin, Base):
    """An append-only order-status entry for audit + the customer/seller timeline."""

    __tablename__ = "order_events"

    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[OrderStatus] = mapped_column(
        str_enum(OrderStatus, "order_status"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now(), nullable=False
    )

    order: Mapped[Order] = relationship(back_populates="events")
