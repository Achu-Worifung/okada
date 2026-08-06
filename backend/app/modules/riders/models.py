"""Rider ORM model — service region, availability and last-known location."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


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

    # The last time the rider was known to be online — refreshed whenever they go
    # online, drop offline, or are reaped offline (never on every heartbeat, so an
    # online session costs no extra writes). It is *not* live presence (that lives
    # in Redis with a short TTL); it is the "last seen working" clock the dormant-
    # rider sweep measures inactivity against. NULL for a rider who has never come
    # online, in which case the sweep counts from sign-up (``created_at``).
    last_online_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Waitlisting: a rider who hasn't come online for a long time is moved to the
    # waitlist by the nightly sweep — *not* banned. Their ``region_id`` is cleared
    # so their spot opens up for an active rider (a full region counts every
    # assigned rider against its cap), and they can't go online until they re-join
    # a region, which clears this flag. It's the platform reclaiming a scarce spot
    # from someone who stopped turning up, and giving them a way back in when
    # there's room — never a punishment on their record.
    waitlisted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    waitlisted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # The region the rider held when they were waitlisted, remembered so a
    # returning rider is offered their old spot back rather than starting from
    # scratch. SET NULL if that region is retired, so the rider simply re-picks.
    # Cleared once they're back in a region (their own or another).
    waitlisted_region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )

    # Note: whether a rider is paid hourly is a *platform-wide* launch setting
    # (see the platform module), not a per-rider attribute — so there's no
    # pay-mode column here. While the launch incentive is on, every rider can
    # clock hourly shifts; when it's off, everyone is on per-delivery pay.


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


class RiderModerationEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One entry in the append-only rider moderation log.

    Every ban and unban writes a row here, so the platform keeps a permanent
    record of *who* moderated *whom*, *why*, and *when* — the ``users.is_banned``
    / ``ban_reason`` fields only hold the latest state, which unbanning clears.
    That history is the evidence of a followed process (the answer to "did you
    act on what you knew about this rider?"), so it is never mutated or deleted;
    ``user_id`` is SET NULL if the account is later removed rather than cascading
    the log away with it.
    """

    __tablename__ = "rider_moderation_log"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    # 'ban' | 'unban'. A plain string, not a DB enum: a log's value set can grow
    # (warnings, notes) without a schema migration.
    action: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # Fingerprint of the admin key that acted — never the key itself.
    actor: Mapped[str] = mapped_column(String(32), nullable=False, default="unknown")
