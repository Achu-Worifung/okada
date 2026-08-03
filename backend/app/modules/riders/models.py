"""Rider ORM model — service region, pay mode, availability and last location."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import RiderPayMode


class Rider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "riders"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    # The service area the rider signed up to work in. Nullable so a rider row
    # can exist before they pick one; SET NULL so retiring a region never
    # deletes riders. Each region caps how many riders it will take (see the
    # regions module).
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), index=True, nullable=True
    )
    is_online: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    vehicle: Mapped[str | None] = mapped_column(String(60), nullable=True)
    current_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    # --- Compensation ------------------------------------------------------
    # How this rider is paid. New riders onboard in the launch default (hourly)
    # and an operator moves them to per-delivery from the admin console. The rate
    # is a per-rider override; when null the launch rate from config applies.
    pay_mode: Mapped[RiderPayMode] = mapped_column(
        str_enum(RiderPayMode, "rider_pay_mode"),
        default=RiderPayMode.PER_DELIVERY,
        nullable=False,
    )
    hourly_rate: Mapped[float | None] = mapped_column(Float, nullable=True)


class RiderShift(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One clock-in → clock-out span for an hourly-paid rider.

    Wages are the source of truth for what an hourly rider earned: the shift
    records the rate at clock-in (so later rate changes don't rewrite history)
    and freezes ``earnings`` when the rider clocks out. An open shift (no
    ``ended_at``) is the rider's current shift; at most one is open at a time.
    """

    __tablename__ = "rider_shifts"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Rate snapshotted at clock-in (GH₵/hour).
    hourly_rate: Mapped[float] = mapped_column(Float, nullable=False)
    # Wage for the shift, frozen at clock-out. 0 while the shift is open.
    earnings: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
