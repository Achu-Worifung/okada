"""Delivery aggregate ORM models — a trip, its packages, and the status timeline.

A ``Delivery`` is one okada trip: a single pickup, one rider, one fare/payment.
A sender can load it with several ``Package`` rows — each its own drop-off,
recipient, and independently tracked status — so one rider run can carry
multiple items ("Amazon style": each package shows its own progress, e.g.
"1 stop away") without booking separate trips.
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utcnow
from app.modules.enums import (
    DeliveryStatus,
    PackageSize,
    PackageStatus,
    PaymentMethod,
    PaymentStatus,
)


def _tracking_code() -> str:
    """A short, human-friendly per-package code (e.g. ``PKG-7F3A2B``)."""
    return f"PKG-{uuid.uuid4().hex[:6].upper()}"


class Delivery(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "deliveries"

    sender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )

    # Route — one pickup; drop-offs live per-package (multi-stop trip).
    pickup_address: Mapped[str] = mapped_column(String(255), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False)
    scheduled_at: Mapped[datetime | None] = mapped_column(nullable=True)

    # Lifecycle (trip-level; see Package.status for per-item progress)
    status: Mapped[DeliveryStatus] = mapped_column(
        str_enum(DeliveryStatus, "delivery_status"),
        default=DeliveryStatus.PENDING,
        index=True,
        nullable=False,
    )

    # Fare breakdown (GH₵) — aggregate across every package's leg, captured at
    # quote time so it is immutable per delivery.
    base_fare: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    distance_fee: Mapped[float] = mapped_column(Float, nullable=False)
    service_fee: Mapped[float] = mapped_column(Float, nullable=False)
    total_fare: Mapped[float] = mapped_column(Float, nullable=False)

    # Payment
    payment_method: Mapped[PaymentMethod] = mapped_column(
        str_enum(PaymentMethod, "payment_method"), nullable=False
    )
    payment_status: Mapped[PaymentStatus] = mapped_column(
        str_enum(PaymentStatus, "payment_status"),
        default=PaymentStatus.PENDING,
        nullable=False,
    )

    events: Mapped[list[DeliveryEvent]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="DeliveryEvent.created_at",
    )
    packages: Mapped[list[Package]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="Package.sequence",
    )


class Package(UUIDPrimaryKeyMixin, Base):
    """One item within a delivery trip — its own drop-off and tracked status."""

    __tablename__ = "packages"

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    tracking_code: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False, default=_tracking_code
    )

    dropoff_address: Mapped[str] = mapped_column(String(255), nullable=False)
    dropoff_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lng: Mapped[float] = mapped_column(Float, nullable=False)

    package_size: Mapped[PackageSize] = mapped_column(
        str_enum(PackageSize, "package_size"), nullable=False
    )
    package_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)

    # This package's slice of the trip fare (leg base+distance+service fee).
    fare: Mapped[float] = mapped_column(Float, nullable=False)
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)

    status: Mapped[PackageStatus] = mapped_column(
        str_enum(PackageStatus, "package_status"),
        default=PackageStatus.PENDING,
        nullable=False,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    delivery: Mapped[Delivery] = relationship(back_populates="packages")


class DeliveryEvent(UUIDPrimaryKeyMixin, Base):
    """An append-only status/location entry powering live tracking and audit."""

    __tablename__ = "delivery_events"

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    status: Mapped[DeliveryStatus] = mapped_column(
        str_enum(DeliveryStatus, "delivery_status"), nullable=False
    )
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, server_default=func.now(), nullable=False
    )

    delivery: Mapped[Delivery] = relationship(back_populates="events")
