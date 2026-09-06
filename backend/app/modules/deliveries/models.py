"""Delivery aggregate ORM models — the delivery and its status event timeline."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin, _utcnow
from app.core.tenancy import TenantScoped
from app.modules.enums import (
    DeliveryStatus,
    PackageSize,
    PaymentMethod,
    PaymentStatus,
    StopStatus,
    VerificationMethod,
)


class Delivery(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "deliveries"

    sender_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    rider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # Links sibling deliveries split from one multi-drop booking (drops that
    # diverged in direction, each on its own rider). Null for a standalone
    # delivery that wasn't split.
    order_group_id: Mapped[uuid.UUID | None] = mapped_column(
        index=True, nullable=True
    )

    # Route
    pickup_address: Mapped[str] = mapped_column(String(255), nullable=False)
    pickup_lat: Mapped[float] = mapped_column(Float, nullable=False)
    pickup_lng: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_address: Mapped[str] = mapped_column(String(255), nullable=False)
    dropoff_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lng: Mapped[float] = mapped_column(Float, nullable=False)

    # Package
    package_size: Mapped[PackageSize] = mapped_column(
        str_enum(PackageSize, "package_size"), nullable=False
    )
    package_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    # Timezone-aware like every other timestamp in the schema. It was naive
    # until migration 0052, which meant PostgreSQL refused to compare it with an
    # aware ``now()`` — a 500 on the exceptions endpoint's "late" bucket that
    # SQLite could not reproduce, and a Celery ETA
    # (``_enqueue_dispatch_after_commit``) with no offset for a fleet the app
    # does not run in the timezone of.
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Lifecycle
    status: Mapped[DeliveryStatus] = mapped_column(
        str_enum(DeliveryStatus, "delivery_status"),
        default=DeliveryStatus.PENDING,
        index=True,
        nullable=False,
    )

    # Fare breakdown (GH₵), captured at quote time so it is immutable per delivery.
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

    # Proof of delivery, chosen by the sender at booking. For OTP,
    # ``verification_code`` is texted to the recipient and the rider must enter
    # it to complete; for PHOTO, ``proof_photo_path`` (a storage key) must be
    # set before completion. NONE leaves completion unguarded (the default).
    verification_method: Mapped[VerificationMethod] = mapped_column(
        str_enum(VerificationMethod, "verification_method"),
        default=VerificationMethod.NONE,
        nullable=False,
    )
    verification_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    proof_photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # When the rider completed the delivery. This is what the payout clearing
    # period and the dispute filing window both measure from, so it needs to be
    # a fact that never moves: ``updated_at`` can't serve, because a rating or a
    # payment write later would silently restart the rider's clearing clock.
    # Null for anything that hasn't reached DELIVERED.
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )

    # Sender's post-delivery rating of the rider (1-5), set at most once.
    rating: Mapped[int | None] = mapped_column(nullable=True)
    rating_note: Mapped[str | None] = mapped_column(String(255), nullable=True)

    events: Mapped[list[DeliveryEvent]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="DeliveryEvent.created_at",
    )

    @property
    def proof_uploaded(self) -> bool:
        """Whether a proof-of-delivery photo has been stored (for DeliveryRead)."""
        return self.proof_photo_path is not None

    # Earlier drop-offs (waypoints) for a multi-stop delivery, in visiting order.
    # Empty for an ordinary single-drop delivery, whose only drop is the
    # dropoff_* fields above (kept as the final destination).
    stops: Mapped[list[DeliveryStop]] = relationship(
        back_populates="delivery",
        cascade="all, delete-orphan",
        order_by="DeliveryStop.sequence",
    )


class DeliveryEvent(TenantScoped, UUIDPrimaryKeyMixin, Base):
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


class DeliveryStop(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One earlier drop-off in a multi-stop delivery — its own recipient,
    package and location. Visited in ``sequence`` order before the delivery's
    final destination (the parent's dropoff_* fields)."""

    __tablename__ = "delivery_stops"

    delivery_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)

    dropoff_address: Mapped[str] = mapped_column(String(255), nullable=False)
    dropoff_lat: Mapped[float] = mapped_column(Float, nullable=False)
    dropoff_lng: Mapped[float] = mapped_column(Float, nullable=False)

    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    recipient_phone: Mapped[str] = mapped_column(String(20), nullable=False)
    package_size: Mapped[PackageSize] = mapped_column(
        str_enum(PackageSize, "package_size"), nullable=False
    )
    package_description: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[StopStatus] = mapped_column(
        str_enum(StopStatus, "stop_status"),
        default=StopStatus.PENDING,
        nullable=False,
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Per-stop proof of delivery, mirroring the parent delivery's chosen method
    # (which applies to every drop). For OTP the code is texted to this stop's
    # recipient; for PHOTO a photo must be uploaded before the stop completes.
    verification_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    proof_photo_path: Mapped[str | None] = mapped_column(String(255), nullable=True)

    @property
    def proof_uploaded(self) -> bool:
        return self.proof_photo_path is not None

    delivery: Mapped[Delivery] = relationship(back_populates="stops")
