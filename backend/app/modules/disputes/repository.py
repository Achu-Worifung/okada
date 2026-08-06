"""Data-access for rider disputes.

The sender-facing reads are owner-scoped; the admin reads deliberately join the
dispute to its delivery and both parties (the kind of cross-aggregate view the
operator console is for), mirroring how ``admin/repository.py`` joins orders.
"""
from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.core.repository import BaseRepository
from app.modules.deliveries.models import Delivery
from app.modules.disputes.models import RiderDispute
from app.modules.enums import DISPUTE_CLOSED_STATUSES, DisputeStatus
from app.modules.users.models import User


class DisputeRepository(BaseRepository[RiderDispute]):
    model = RiderDispute

    async def get_for_delivery_by_sender(
        self, delivery_id: uuid.UUID, sender_id: uuid.UUID
    ) -> RiderDispute | None:
        """The sender's existing dispute on a delivery, if any — one per pair."""
        result = await self.session.execute(
            select(RiderDispute).where(
                RiderDispute.delivery_id == delivery_id,
                RiderDispute.sender_id == sender_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderDispute]:
        result = await self.session.execute(
            select(RiderDispute)
            .where(RiderDispute.sender_id == sender_id)
            .order_by(RiderDispute.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    # --- Admin (cross-aggregate) -----------------------------------------

    async def open_count(self) -> int:
        """Disputes still awaiting operator action (not resolved/dismissed)."""
        result = await self.session.execute(
            select(func.count(RiderDispute.id)).where(
                RiderDispute.status.notin_(DISPUTE_CLOSED_STATUSES)
            )
        )
        return int(result.scalar_one())

    async def count(self, *, status: DisputeStatus | None) -> int:
        stmt = select(func.count(RiderDispute.id))
        if status is not None:
            stmt = stmt.where(RiderDispute.status == status)
        return int((await self.session.execute(stmt)).scalar_one())

    async def list_with_context(
        self, *, status: DisputeStatus | None, limit: int, offset: int
    ) -> list[tuple[RiderDispute, User | None, User | None, Delivery | None]]:
        """Disputes newest-first, each joined to its two parties and delivery."""
        sender = aliased(User)
        rider = aliased(User)
        stmt = (
            select(RiderDispute, sender, rider, Delivery)
            .join(sender, RiderDispute.sender_id == sender.id, isouter=True)
            .join(rider, RiderDispute.rider_id == rider.id, isouter=True)
            .join(Delivery, RiderDispute.delivery_id == Delivery.id, isouter=True)
            .order_by(RiderDispute.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        if status is not None:
            stmt = stmt.where(RiderDispute.status == status)
        result = await self.session.execute(stmt)
        return [(d, s, r, dl) for d, s, r, dl in result.all()]

    async def get_with_context(
        self, dispute_id: uuid.UUID
    ) -> tuple[RiderDispute, User | None, User | None, Delivery | None] | None:
        sender = aliased(User)
        rider = aliased(User)
        result = await self.session.execute(
            select(RiderDispute, sender, rider, Delivery)
            .join(sender, RiderDispute.sender_id == sender.id, isouter=True)
            .join(rider, RiderDispute.rider_id == rider.id, isouter=True)
            .join(Delivery, RiderDispute.delivery_id == Delivery.id, isouter=True)
            .where(RiderDispute.id == dispute_id)
        )
        row = result.one_or_none()
        if row is None:
            return None
        dispute, s, r, dl = row
        return dispute, s, r, dl
