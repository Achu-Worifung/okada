"""Data-access layer for the delivery aggregate."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.enums import DeliveryStatus
from app.modules.riders.models import Rider
from app.modules.users.models import User

# A rider is actively carrying out a delivery in these states.
_ACTIVE_STATUSES = (
    DeliveryStatus.ACCEPTED,
    DeliveryStatus.PICKED_UP,
    DeliveryStatus.IN_TRANSIT,
)


class DeliveryRepository(BaseRepository[Delivery]):
    model = Delivery

    async def get_active_for_rider(self, rider_id: uuid.UUID) -> Delivery | None:
        """The rider's current in-progress delivery, if any (live location + re-hydration)."""
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.rider_id == rider_id, Delivery.status.in_(_ACTIVE_STATUSES))
            .options(selectinload(Delivery.events), selectinload(Delivery.stops))
            .order_by(Delivery.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_with_events(self, delivery_id: uuid.UUID) -> Delivery | None:
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.id == delivery_id)
            .options(selectinload(Delivery.events), selectinload(Delivery.stops))
        )
        return result.scalar_one_or_none()

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.sender_id == sender_id)
            .options(selectinload(Delivery.events), selectinload(Delivery.stops))
            .order_by(Delivery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def list_for_rider(
        self, rider_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        """Completed job history for a rider (earnings screen)."""
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.rider_id == rider_id, Delivery.status == DeliveryStatus.DELIVERED)
            .options(selectinload(Delivery.events), selectinload(Delivery.stops))
            .order_by(Delivery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def earnings_for_rider(self, rider_id: uuid.UUID) -> tuple[int, float]:
        """(completed delivery count, total fare earned) for a rider."""
        result = await self.session.execute(
            select(func.count(Delivery.id), func.coalesce(func.sum(Delivery.total_fare), 0.0))
            .where(Delivery.rider_id == rider_id, Delivery.status == DeliveryStatus.DELIVERED)
        )
        count, total = result.one()
        return int(count), float(total)

    async def get_rider_summary(
        self, rider_id: uuid.UUID
    ) -> tuple[str | None, str | None, float | None] | None:
        """(name, vehicle, average rating) for an assigned rider — the public
        tracking card's rider details. None if the user id has no account.

        The rating is averaged over every rated delivery this rider completed,
        so it reflects the rider, not the trip being tracked."""
        result = await self.session.execute(
            select(User.name, Rider.vehicle, func.avg(Delivery.rating))
            .select_from(User)
            .outerjoin(Rider, Rider.user_id == User.id)
            .outerjoin(
                Delivery,
                (Delivery.rider_id == User.id) & (Delivery.rating.isnot(None)),
            )
            .where(User.id == rider_id)
            .group_by(User.name, Rider.vehicle)
        )
        row = result.first()
        if row is None:
            return None
        name, vehicle, avg_rating = row
        return name, vehicle, (round(float(avg_rating), 1) if avg_rating is not None else None)

    async def add_event(self, event: DeliveryEvent) -> DeliveryEvent:
        self.session.add(event)
        await self.session.flush()
        return event

    async def save(self, delivery: Delivery) -> Delivery:
        """Flush pending changes on an already-tracked delivery (e.g. a rating)."""
        await self.session.flush()
        return delivery

    async def add_stop(self, stop: DeliveryStop) -> DeliveryStop:
        self.session.add(stop)
        await self.session.flush()
        return stop
