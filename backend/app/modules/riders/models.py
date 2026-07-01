"""Rider ORM model — availability and last-known location.

Stub for the rider flow (screens 13–16): the table and basic state exist so the
sender flow can reference an assigned rider, with job dispatch built out later.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Float, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class Rider(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "riders"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    is_online: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    vehicle: Mapped[str | None] = mapped_column(String(60), nullable=True)
    current_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    current_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
