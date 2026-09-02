"""Demand aggregate ORM model — one row per place per hour-of-week.

Derived, never authored: every row is recomputed from ``deliveries`` by the
nightly rebuild, so the table can be dropped and regenerated at any time. It
exists because the read path (a rider's map, polled while they ride) can't
afford to scan three months of deliveries per request.
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped


class DemandCell(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """How busy one geohash cell is in one hour of the week."""

    __tablename__ = "demand_cells"

    # The cell, at ``demand_geohash_precision`` characters. Sized for 12 so the
    # precision can be raised later without a migration.
    geohash: Mapped[str] = mapped_column(String(12), nullable=False)

    # The slot, read straight off the delivery's ``created_at`` in UTC.
    #
    # Ghana is UTC+0, so the UTC hour *is* the local hour — there is deliberately
    # no timezone conversion anywhere in this module. Don't "fix" this by
    # applying an offset; it would shift every cell by that offset. It only
    # becomes wrong if the platform launches somewhere off GMT, at which point
    # the conversion belongs here, in the aggregator, and in the read path
    # together.
    day_of_week: Mapped[int] = mapped_column(Integer, nullable=False)  # 0 = Monday
    hour: Mapped[int] = mapped_column(Integer, nullable=False)  # 0–23

    # Raw deliveries booked from this cell in this slot across the window. Kept
    # alongside the score because it's the honest number to show a rider ("14
    # orders here on a Friday evening") where a normalised score isn't.
    sample_count: Mapped[int] = mapped_column(Integer, nullable=False)
    # How many of those found no rider at all. The strongest signal in the set:
    # a place and time where the platform had work and nobody to give it to.
    unmet_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Recency-weighted demand, normalised 0–1 against the busiest cell *in this
    # same slot* — so a quiet 3am still renders with usable contrast instead of
    # every cell washing out against Friday's peak.
    score: Mapped[float] = mapped_column(Float, nullable=False)
    # Mean fare of the samples, so a rider can weigh a far hotspot against a
    # near one rather than chasing volume alone.
    avg_fare: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    # The cell's midpoint, denormalised at write time so the read path never
    # decodes a geohash per row on a request a rider makes every few minutes.
    center_lat: Mapped[float] = mapped_column(Float, nullable=False)
    center_lng: Mapped[float] = mapped_column(Float, nullable=False)

    # When the rebuild that produced this row ran. Lets the API tell a client
    # "this is from last night" rather than presenting stale cells as current.
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "geohash", "day_of_week", "hour", name="uq_demand_cells_cell_slot"
        ),
        # Every read filters on the slot first, then narrows by position.
        Index("ix_demand_cells_slot", "day_of_week", "hour"),
    )
