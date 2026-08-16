"""HTTP routes for the demand module — the rider's busy-areas heatmap."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query

from app.core.security import CurrentUserId
from app.modules.demand import geohash
from app.modules.demand.deps import DemandQueryServiceDep
from app.modules.demand.models import DemandCell
from app.modules.demand.schemas import (
    CellBoundsRead,
    DemandCellRead,
    DemandHeatmapRead,
)
from app.modules.demand.service import level_for, slot_for

router = APIRouter(prefix="/demand", tags=["demand"])


@router.get("/heatmap", response_model=DemandHeatmapRead)
async def demand_heatmap(
    _user_id: CurrentUserId,
    service: DemandQueryServiceDep,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
    radius_km: Annotated[float, Query(gt=0, le=50)] = 8.0,
    horizon_h: Annotated[int, Query(ge=0, le=6)] = 0,
) -> DemandHeatmapRead:
    """Where deliveries usually come from around here, in a given hour.

    Built from the last few weeks of bookings, weighted toward recent ones and
    toward bookings that never found a rider. ``horizon_h`` shifts the answer
    forward from now, so a rider can see where to be at the end of their ride
    rather than only where the work is this minute.

    Authenticated but not rider-only, matching ``GET /riders/nearby``: the cells
    are aggregates over a ~1 km grid with a minimum sample count, so there's
    nothing here that identifies a person or a booking.
    """
    cells, slot_at = await service.heatmap(
        lat, lng, radius_km=radius_km, horizon_h=horizon_h
    )
    day_of_week, hour = slot_for(slot_at)
    return DemandHeatmapRead(
        slot_at=slot_at,
        day_of_week=day_of_week,
        hour=hour,
        # Every row comes from the same rebuild, so the first is representative.
        computed_at=cells[0].computed_at if cells else None,
        cells=[_read(cell) for cell in cells],
    )


def _read(cell: DemandCell) -> DemandCellRead:
    """Serialize a cell, adding the drawable bounds and the busy-ness band."""
    box = geohash.bounds(cell.geohash)
    return DemandCellRead(
        geohash=cell.geohash,
        center_lat=cell.center_lat,
        center_lng=cell.center_lng,
        bounds=CellBoundsRead(
            south=box.south, north=box.north, west=box.west, east=box.east
        ),
        score=cell.score,
        level=level_for(cell.score),
        sample_count=cell.sample_count,
        unmet_count=cell.unmet_count,
        avg_fare=cell.avg_fare,
    )
