"""Turning booking history into "be here, at this hour".

Two halves, deliberately kept apart: :class:`DemandAggregator` runs nightly and
writes cells, :class:`DemandQueryService` runs on a rider's request and only
reads them. Nothing on the request path touches ``deliveries``.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.modules.demand import geohash
from app.modules.demand.models import DemandCell
from app.modules.demand.repository import (
    BoundingBox,
    DemandCellRepository,
    DemandSampleRepository,
)
from app.modules.demand.schemas import DemandLevel
from app.modules.riders.privacy import haversine_km

# Degrees of latitude per kilometre — constant everywhere. Longitude narrows
# with latitude, so its conversion is done per-point below.
_KM_PER_DEG_LAT = 110.574

# Score thresholds the API reports as a level. Bucketed here, once, so the two
# clients can't disagree about what "busy" means.
_HIGH = 0.66
_MEDIUM = 0.33


def level_for(score: float) -> DemandLevel:
    """Which band a normalised score falls in."""
    if score >= _HIGH:
        return DemandLevel.HIGH
    if score >= _MEDIUM:
        return DemandLevel.MEDIUM
    return DemandLevel.LOW


@dataclass(slots=True)
class _Bucket:
    """Running totals for one cell in one slot, while the rebuild streams."""

    weight: float = 0.0
    samples: int = 0
    unmet: int = 0
    fare_total: float = 0.0
    center: tuple[float, float] = field(default=(0.0, 0.0))


def slot_for(moment: datetime) -> tuple[int, int]:
    """The ``(day_of_week, hour)`` slot a moment falls in.

    UTC throughout — Ghana is UTC+0, so this is also the local hour. See the
    note on :class:`~app.modules.demand.models.DemandCell` before adding an
    offset here.
    """
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    else:
        moment = moment.astimezone(UTC)
    return moment.weekday(), moment.hour


class DemandAggregator:
    """Rebuilds every demand cell from the last few weeks of bookings.

    A full recompute rather than an incremental roll-up. At this volume the scan
    is cheap, and it is self-healing: an incremental watermark drifts the first
    time a task is retried or history is backfilled, and then quietly
    double-counts forever with nothing to notice it.
    """

    def __init__(
        self,
        samples: DemandSampleRepository,
        cells: DemandCellRepository,
        settings: Settings,
    ) -> None:
        self._samples = samples
        self._cells = cells
        self._settings = settings

    async def rebuild(self, *, now: datetime | None = None) -> int:
        """Recompute the whole table. Returns how many cells were written."""
        now = now or datetime.now(UTC)
        since = now - timedelta(weeks=self._settings.demand_window_weeks)
        precision = self._settings.demand_geohash_precision
        half_life = self._settings.demand_half_life_days
        unmet_weight = self._settings.demand_unmet_weight

        buckets: dict[tuple[str, int, int], _Bucket] = defaultdict(_Bucket)

        async for sample in self._samples.pickups_since(since):
            cell = geohash.encode(sample.lat, sample.lng, precision)
            day_of_week, hour = slot_for(sample.created_at)

            # Recency: a booking decays to half its weight every ``half_life``
            # days, so last week's pattern outvotes a pattern from a quarter ago
            # without the older data being thrown away outright.
            age_days = max((now - _aware(sample.created_at)).total_seconds(), 0) / 86_400
            weight = 0.5 ** (age_days / half_life)
            if sample.unmet:
                weight *= unmet_weight

            bucket = buckets[(cell, day_of_week, hour)]
            bucket.weight += weight
            bucket.samples += 1
            bucket.unmet += 1 if sample.unmet else 0
            bucket.fare_total += sample.fare
            if bucket.samples == 1:
                bucket.center = geohash.bounds(cell).center

        # A cell built from one or two bookings isn't a pattern, it's a
        # coincidence — and at this resolution it can be a single address. Drop
        # it: this is both the quality floor and the privacy floor.
        minimum = self._settings.demand_min_samples
        buckets = {key: b for key, b in buckets.items() if b.samples >= minimum}

        # Normalise within each slot, not globally. Against a global maximum,
        # every hour outside Friday evening would render as empty; a rider
        # working Tuesday morning needs to see where Tuesday morning is busy.
        slot_peak: dict[tuple[int, int], float] = defaultdict(float)
        for (_, day_of_week, hour), bucket in buckets.items():
            slot = (day_of_week, hour)
            slot_peak[slot] = max(slot_peak[slot], bucket.weight)

        rows = [
            DemandCell(
                geohash=cell,
                day_of_week=day_of_week,
                hour=hour,
                sample_count=bucket.samples,
                unmet_count=bucket.unmet,
                score=round(bucket.weight / slot_peak[(day_of_week, hour)], 4),
                avg_fare=round(bucket.fare_total / bucket.samples, 2),
                center_lat=bucket.center[0],
                center_lng=bucket.center[1],
                computed_at=now,
            )
            for (cell, day_of_week, hour), bucket in buckets.items()
        ]
        return await self._cells.replace_all(rows)


class DemandQueryService:
    """Reads the cells a rider should see around them, for a given hour."""

    def __init__(self, cells: DemandCellRepository) -> None:
        self._cells = cells

    async def heatmap(
        self,
        lat: float,
        lng: float,
        *,
        radius_km: float,
        horizon_h: int = 0,
        now: datetime | None = None,
    ) -> tuple[list[DemandCell], datetime]:
        """Cells within ``radius_km``, for the slot ``horizon_h`` hours ahead.

        Returns the cells (busiest first) and the moment they describe, so the
        caller can label what the rider is looking at rather than leaving "+2h"
        to be worked out on the client.
        """
        now = now or datetime.now(UTC)
        target = now + timedelta(hours=horizon_h)
        day_of_week, hour = slot_for(target)

        cells = await self._cells.for_slot(day_of_week, hour, box=_box(lat, lng, radius_km))
        # The box is a square around a circle; trim the corners so a rider isn't
        # shown a cell further away than the radius they asked for.
        return [
            cell
            for cell in cells
            if haversine_km(lat, lng, cell.center_lat, cell.center_lng) <= radius_km
        ], target


def _aware(moment: datetime) -> datetime:
    """Treat a naive timestamp as UTC.

    SQLite hands back naive datetimes where PostgreSQL returns aware ones, and
    the test suite runs on the former — without this, the age subtraction below
    raises only under Postgres, which is the worst place to find out.
    """
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _box(lat: float, lng: float, radius_km: float) -> BoundingBox:
    """The smallest lat/lng square containing the circle around a point."""
    lat_delta = radius_km / _KM_PER_DEG_LAT
    # Longitude degrees shrink toward the poles; guard the cosine so a query at
    # a pole widens to the whole range instead of dividing by zero.
    lng_delta = radius_km / (_KM_PER_DEG_LAT * max(math.cos(math.radians(lat)), 1e-9))
    return BoundingBox(
        south=lat - lat_delta,
        north=lat + lat_delta,
        west=lng - lng_delta,
        east=lng + lng_delta,
    )
