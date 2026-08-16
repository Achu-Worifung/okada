"""Pydantic schemas for the demand module."""
from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class DemandLevel(StrEnum):
    """How busy a cell is, as a band rather than a raw score.

    Resolved on the server so the app never picks its own thresholds — two
    clients disagreeing about what counts as "busy" would put riders in
    different places off the same data.
    """

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class CellBoundsRead(BaseModel):
    """The corners of a cell, so a client can draw it without a geohash decoder."""

    south: float
    north: float
    west: float
    east: float


class DemandCellRead(BaseModel):
    """One shaded cell on the rider's map."""

    model_config = ConfigDict(from_attributes=True)

    geohash: str
    center_lat: float
    center_lng: float
    bounds: CellBoundsRead
    # Normalised 0–1 within this slot; drives the shading opacity.
    score: float
    level: DemandLevel
    # The honest counts behind the shading — worth showing a rider who taps a
    # cell, where a normalised score would mean nothing to them.
    sample_count: int
    unmet_count: int
    avg_fare: float


class DemandHeatmapRead(BaseModel):
    """The heatmap for one hour, around one point."""

    # The hour these cells describe (UTC, which is also Ghana local time), so
    # the app can label a "+2h" view with the hour it actually means.
    slot_at: datetime
    day_of_week: int
    hour: int
    # When the nightly rebuild that produced these cells ran. Null when the
    # heatmap is empty, since there's no row to read it from.
    computed_at: datetime | None
    cells: list[DemandCellRead]
