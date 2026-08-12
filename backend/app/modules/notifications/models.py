"""Device push tokens, the per-user in-app notification inbox, and the log of
operator-authored broadcasts."""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class DeviceToken(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "device_tokens"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    platform: Mapped[str] = mapped_column(String(16), nullable=False)  # android/ios/web


class Notification(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One inbox entry. Written for every event we (would) push, whether or not
    FCM is configured — the in-app bell must work in dev and for users who
    declined push permission."""

    __tablename__ = "notifications"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(24), nullable=False)  # offer/status/order_status
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(String(255), nullable=False)
    delivery_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("deliveries.id", ondelete="CASCADE"), nullable=True
    )
    order_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=True
    )
    read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Announcement(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One operator-authored broadcast, kept after the fact.

    A broadcast fans out into N rows of :class:`Notification` and cannot be
    recalled, so the only way an operator can answer "did that send?" is if we
    keep the record. That matters most on a flaky connection: without this the
    honest answer to a timed-out send is "retry and hope", which double-pushes
    the platform.

    ``idempotency_key`` is what makes the retry safe. The client mints one per
    composed message and replays it on retry; a second POST under the same key
    returns this row instead of fanning out again.
    """

    __tablename__ = "announcements"

    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(String(255), nullable=False)
    target: Mapped[str] = mapped_column(String(16), nullable=False)
    region_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("regions.id", ondelete="SET NULL"), nullable=True
    )
    recipient_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    idempotency_key: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
