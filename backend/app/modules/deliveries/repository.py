"""Data-access layer for the delivery aggregate."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery, DeliveryEvent, DeliveryRating
from app.modules.enums import DeliveryStatus

# A rider is actively carrying out a delivery in these states.
_ACTIVE_STATUSES = (
    DeliveryStatus.ACCEPTED,
    DeliveryStatus.PICKED_UP,
    DeliveryStatus.IN_TRANSIT,
)


class DeliveryRepository(BaseRepository[Delivery]):
    model = Delivery

    async def get_active_for_rider(
        self, rider_id: uuid.UUID, *, with_events: bool = False
    ) -> Delivery | None:
        """The rider's current in-progress delivery, if any.

        The live-location heartbeat only needs the row (default), so it stays a
        single query; the re-hydration endpoint asks for ``with_events`` to
        serialize a full :class:`DeliveryRead`.
        """
        query = (
            select(Delivery)
            .where(Delivery.rider_id == rider_id, Delivery.status.in_(_ACTIVE_STATUSES))
            .order_by(Delivery.created_at.desc())
            .limit(1)
        )
        if with_events:
            query = query.options(selectinload(Delivery.events))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_with_events(self, delivery_id: uuid.UUID) -> Delivery | None:
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.id == delivery_id)
            .options(selectinload(Delivery.events))
        )
        return result.scalar_one_or_none()

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.sender_id == sender_id)
            .options(selectinload(Delivery.events))
            .order_by(Delivery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def add_event(self, event: DeliveryEvent) -> DeliveryEvent:
        self.session.add(event)
        await self.session.flush()
        return event

    async def get_rating(self, delivery_id: uuid.UUID) -> DeliveryRating | None:
        result = await self.session.execute(
            select(DeliveryRating).where(DeliveryRating.delivery_id == delivery_id)
        )
        return result.scalar_one_or_none()

    async def add_rating(self, rating: DeliveryRating) -> DeliveryRating:
        self.session.add(rating)
        await self.session.flush()
        return rating
