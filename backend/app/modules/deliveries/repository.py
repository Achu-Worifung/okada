"""Data-access layer for the delivery aggregate."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryStop
from app.modules.disputes.models import RiderDispute
from app.modules.enums import (
    DISPUTE_CLOSED_STATUSES,
    DeliveryStatus,
    DisputeOutcome,
)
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

    @staticmethod
    def _held_delivery_ids():
        """Deliveries whose fare a dispute has frozen.

        Two cases: a dispute still under review (nobody has decided whose money
        it is), and one closed in the sender's favour (it is the sender's now,
        refunded or owed). A dispute closed any other way stops matching here,
        and that is the whole of "releasing" a hold — no writes, no ledger entry,
        the fare simply rejoins the balance on the next read.

        Distinct ids rather than a join, so a delivery that somehow carried two
        disputes can't have its fare counted twice.
        """
        return (
            select(RiderDispute.delivery_id)
            .where(
                or_(
                    RiderDispute.status.notin_(DISPUTE_CLOSED_STATUSES),
                    RiderDispute.outcome == DisputeOutcome.REFUND_SENDER,
                )
            )
            .distinct()
            .scalar_subquery()
        )

    async def held_fare_for_rider(self, rider_id: uuid.UUID) -> float:
        """Fare frozen by a dispute, whether or not it has finished clearing."""
        result = await self.session.execute(
            select(func.coalesce(func.sum(Delivery.total_fare), 0.0)).where(
                Delivery.rider_id == rider_id,
                Delivery.status == DeliveryStatus.DELIVERED,
                Delivery.id.in_(self._held_delivery_ids()),
            )
        )
        return float(result.scalar_one())

    async def withdrawable_fare_for_rider(
        self, rider_id: uuid.UUID, *, cleared_before: datetime | None
    ) -> float:
        """Fare the rider can actually take out: cleared, and not under dispute.

        ``cleared_before`` is the cutoff — a delivery completed at or before it
        has cleared, anything later is still settling. None means no clearing
        period is configured and every completed fare counts immediately.

        Held fares are excluded *here* rather than subtracted by the caller. That
        keeps the three buckets (withdrawable, still clearing, held) disjoint, so
        a fare that is both disputed and inside the clearing window is withheld
        once instead of twice.

        A DELIVERED row with no ``delivered_at`` counts as cleared. Those are
        deliveries predating the column whose backfill found no event to date
        them — withholding a rider's old money forever because we can't say
        exactly when they earned it is the worse failure.
        """
        stmt = select(func.coalesce(func.sum(Delivery.total_fare), 0.0)).where(
            Delivery.rider_id == rider_id,
            Delivery.status == DeliveryStatus.DELIVERED,
            Delivery.id.notin_(self._held_delivery_ids()),
        )
        if cleared_before is not None:
            stmt = stmt.where(
                or_(
                    Delivery.delivered_at.is_(None),
                    Delivery.delivered_at <= cleared_before,
                )
            )
        result = await self.session.execute(stmt)
        return float(result.scalar_one())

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
