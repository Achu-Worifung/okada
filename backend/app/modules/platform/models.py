"""Platform settings — a single-row table of runtime-tunable operations knobs.

Right now it holds the launch hourly-pay switch. It's a singleton (one row,
under a fixed id) so reads and writes always target the same record and an
operator's change takes effect platform-wide immediately, without a redeploy.
"""
from __future__ import annotations

import uuid

from sqlalchemy import Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin

# The one row's fixed primary key, so get-or-create is idempotent.
SETTINGS_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")


class PlatformSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "platform_settings"

    # Launch incentive: while on, riders are paid a flat hourly wage for time on
    # shift (so they still earn when there aren't deliveries to take). Turned off
    # once sender demand can sustain per-delivery pay.
    hourly_pay_enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )
    hourly_rate: Mapped[float] = mapped_column(Float, default=15.0, nullable=False)
