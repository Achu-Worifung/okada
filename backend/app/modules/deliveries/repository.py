"""Data-access layer for the delivery aggregate."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery, DeliveryEvent


class DeliveryRepository(BaseRepository[Delivery]):
    model = Delivery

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
