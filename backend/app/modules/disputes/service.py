"""Business logic for rider disputes — the sender-facing filing/listing and the
operator-facing triage the admin console drives."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.modules.deliveries.models import Delivery
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.disputes.models import RiderDispute
from app.modules.disputes.repository import DisputeRepository
from app.modules.disputes.schemas import (
    AdminDisputePage,
    AdminDisputeRead,
    DisputeCreate,
    DisputeResolve,
)
from app.modules.enums import DISPUTE_CLOSED_STATUSES, DisputeStatus
from app.modules.users.models import User


class DisputeService:
    def __init__(
        self, repository: DisputeRepository, deliveries: DeliveryRepository
    ) -> None:
        self._repo = repository
        self._deliveries = deliveries

    # --- Sender-facing ----------------------------------------------------

    async def open(self, sender_id: uuid.UUID, payload: DisputeCreate) -> RiderDispute:
        """File a dispute about the rider on one of the sender's deliveries."""
        delivery = await self._deliveries.get(payload.delivery_id)
        if delivery is None:
            raise NotFoundError("Delivery not found.")
        if delivery.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this delivery.")
        if delivery.rider_id is None:
            raise ConflictError(
                "This delivery had no rider assigned, so there's nothing to dispute."
            )
        # One dispute per (delivery, sender): a second complaint about the same
        # order is a comment on the first, not a new case.
        existing = await self._repo.get_for_delivery_by_sender(
            payload.delivery_id, sender_id
        )
        if existing is not None:
            raise ConflictError("You've already opened a dispute for this delivery.")
        dispute = RiderDispute(
            delivery_id=delivery.id,
            sender_id=sender_id,
            rider_id=delivery.rider_id,
            reason=payload.reason,
            description=payload.description.strip(),
            status=DisputeStatus.OPEN,
        )
        return await self._repo.add(dispute)

    async def list_for_sender(
        self, sender_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[RiderDispute]:
        return await self._repo.list_for_sender(sender_id, limit=limit, offset=offset)

    async def get_for_sender(
        self, dispute_id: uuid.UUID, sender_id: uuid.UUID
    ) -> RiderDispute:
        dispute = await self._repo.get(dispute_id)
        if dispute is None:
            raise NotFoundError("Dispute not found.")
        if dispute.sender_id != sender_id:
            raise ForbiddenError("You do not have access to this dispute.")
        return dispute

    # --- Admin-facing -----------------------------------------------------

    async def list_for_admin(
        self, *, status: DisputeStatus | None, limit: int, offset: int
    ) -> AdminDisputePage:
        total = await self._repo.count(status=status)
        open_total = await self._repo.open_count()
        rows = await self._repo.list_with_context(
            status=status, limit=limit, offset=offset
        )
        return AdminDisputePage(
            total=total,
            open_total=open_total,
            items=[self._admin_row(d, s, r, dl) for d, s, r, dl in rows],
        )

    async def get_for_admin(self, dispute_id: uuid.UUID) -> AdminDisputeRead:
        found = await self._repo.get_with_context(dispute_id)
        if found is None:
            raise NotFoundError("Dispute not found.")
        return self._admin_row(*found)

    async def resolve(
        self, dispute_id: uuid.UUID, payload: DisputeResolve, *, actor: str
    ) -> RiderDispute:
        """Advance or close a dispute. Banning the rider is orchestrated by the
        caller (the admin router) so ban logic stays in one place."""
        dispute = await self._repo.get(dispute_id)
        if dispute is None:
            raise NotFoundError("Dispute not found.")
        if dispute.status in DISPUTE_CLOSED_STATUSES:
            raise ConflictError("This dispute is already closed.")
        dispute.status = payload.status
        if payload.status in DISPUTE_CLOSED_STATUSES:
            dispute.resolution_note = payload.note
            dispute.resolved_by = actor
            dispute.resolved_at = datetime.now(UTC)
        await self._repo.session.flush()
        return dispute

    # --- serialization ----------------------------------------------------

    @staticmethod
    def _admin_row(
        dispute: RiderDispute,
        sender: User | None,
        rider: User | None,
        delivery: Delivery | None,
    ) -> AdminDisputeRead:
        return AdminDisputeRead(
            id=dispute.id,
            delivery_id=dispute.delivery_id,
            rider_id=dispute.rider_id,
            reason=dispute.reason,
            description=dispute.description,
            status=dispute.status,
            resolution_note=dispute.resolution_note,
            created_at=dispute.created_at,
            resolved_at=dispute.resolved_at,
            sender_id=dispute.sender_id,
            sender_name=sender.name if sender else None,
            sender_phone=sender.phone if sender else None,
            rider_name=rider.name if rider else None,
            rider_phone=rider.phone if rider else None,
            rider_banned=rider.is_banned if rider else False,
            pickup_address=delivery.pickup_address if delivery else "",
            dropoff_address=delivery.dropoff_address if delivery else "",
            delivery_status=delivery.status.value if delivery else "",
            total_fare=delivery.total_fare if delivery else 0.0,
        )
