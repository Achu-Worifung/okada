"""Data-access layer for the delivery aggregate."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery, DeliveryEvent, Package
from app.modules.enums import DeliveryStatus

# A rider is actively carrying out a delivery in these states.
_ACTIVE_STATUSES = (
    DeliveryStatus.ACCEPTED,
    DeliveryStatus.PICKED_UP,
    DeliveryStatus.IN_TRANSIT,
)

_EAGER = (selectinload(Delivery.events), selectinload(Delivery.packages))


class DeliveryRepository(BaseRepository[Delivery]):
    model = Delivery

    async def get_active_for_rider(self, rider_id: uuid.UUID) -> Delivery | None:
        """The rider's current in-progress delivery, if any (for live location)."""
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.rider_id == rider_id, Delivery.status.in_(_ACTIVE_STATUSES))
            .order_by(Delivery.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_with_events(self, delivery_id: uuid.UUID) -> Delivery | None:
        result = await self.session.execute(
            select(Delivery).where(Delivery.id == delivery_id).options(*_EAGER)
        )
        return result.scalar_one_or_none()

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Delivery]:
        result = await self.session.execute(
            select(Delivery)
            .where(Delivery.sender_id == sender_id)
            .options(*_EAGER)
            .order_by(Delivery.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def add_event(self, event: DeliveryEvent) -> DeliveryEvent:
        self.session.add(event)
        await self.session.flush()
        return event

    async def add_package(self, package: Package) -> Package:
        self.session.add(package)
        await self.session.flush()
        return package

    async def get_package(self, package_id: uuid.UUID) -> Package | None:
        result = await self.session.execute(select(Package).where(Package.id == package_id))
        return result.scalar_one_or_none()
