"""Data access for the demand aggregate — reading samples, writing cells."""
from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.deliveries.models import Delivery
from app.modules.demand.models import DemandCell
from app.modules.enums import DeliveryStatus


@dataclass(frozen=True, slots=True)
class DemandSample:
    """One booking, reduced to just what the aggregate needs."""

    lat: float
    lng: float
    created_at: datetime
    status: DeliveryStatus
    fare: float

    @property
    def unmet(self) -> bool:
        """Whether this booking never found a rider."""
        return self.status is DeliveryStatus.EXPIRED


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """A coarse lat/lng window, used to narrow a slot query in SQL."""

    south: float
    north: float
    west: float
    east: float


class DemandSampleRepository:
    """Reads booking history out of ``deliveries`` as demand samples."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def pickups_since(
        self, since: datetime, *, batch_size: int = 2_000
    ) -> AsyncIterator[DemandSample]:
        """Stream every booking made since ``since``, at its pickup point.

        Pickups, never drop-offs. A pickup is a store front or a sender's
        handover point; a drop-off is a customer's home address, and an
        aggregate over home addresses is a map of where people live.

        Cancelled deliveries are excluded — a booking the sender withdrew was
        never demand a rider could have served. Expired ones are kept and
        weighted *up* by the aggregator: those are exactly the places and times
        where work existed and no rider was there.

        Streamed rather than loaded whole, and selected as bare columns rather
        than ORM entities, because the window is every delivery in three months.
        """
        stmt = (
            select(
                Delivery.pickup_lat,
                Delivery.pickup_lng,
                Delivery.created_at,
                Delivery.status,
                Delivery.total_fare,
            )
            .where(
                Delivery.created_at >= since,
                Delivery.status != DeliveryStatus.CANCELLED,
            )
            .execution_options(yield_per=batch_size)
        )
        result = await self.session.stream(stmt)
        async for lat, lng, created_at, status, fare in result:
            yield DemandSample(
                lat=lat,
                lng=lng,
                created_at=created_at,
                status=status,
                fare=fare or 0.0,
            )


class DemandCellRepository:
    """Reads and replaces the derived demand cells."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def replace_all(self, cells: Sequence[DemandCell]) -> int:
        """Swap the whole table for a freshly computed set.

        Delete-then-insert in the caller's transaction, so a failed rebuild
        rolls back to the previous night's cells rather than leaving riders
        with a half-built map.
        """
        await self.session.execute(delete(DemandCell))
        self.session.add_all(cells)
        await self.session.flush()
        return len(cells)

    async def for_slot(
        self, day_of_week: int, hour: int, *, box: BoundingBox
    ) -> list[DemandCell]:
        """Cells in one hour-of-week whose centre falls inside ``box``.

        The box is the cheap pre-filter that the composite ``(day_of_week,
        hour)`` index serves; the caller trims the exact circle in Python.
        """
        stmt = (
            select(DemandCell)
            .where(
                DemandCell.day_of_week == day_of_week,
                DemandCell.hour == hour,
                DemandCell.center_lat >= box.south,
                DemandCell.center_lat <= box.north,
                DemandCell.center_lng >= box.west,
                DemandCell.center_lng <= box.east,
            )
            .order_by(DemandCell.score.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())
