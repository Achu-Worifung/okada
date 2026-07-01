"""HTTP routes for the payments module.

Read-only for senders: payment creation happens as part of booking a delivery
(see :class:`DeliveryService`). This exposes the payment history of a delivery.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.security import CurrentUserId, DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.payments.repository import PaymentRepository
from app.modules.payments.schemas import PaymentRead

router = APIRouter(prefix="/deliveries", tags=["payments"])


@router.get("/{delivery_id}/payments", response_model=list[PaymentRead])
async def list_payments(
    delivery_id: uuid.UUID,
    user_id: CurrentUserId,
    session: DbSession,
) -> list[PaymentRead]:
    delivery = await DeliveryRepository(session).get(delivery_id)
    if delivery is None:
        raise NotFoundError("Delivery not found.")
    if delivery.sender_id != user_id:
        raise ForbiddenError("You do not have access to this delivery.")
    payments = await PaymentRepository(session).list_for_delivery(delivery_id)
    return [PaymentRead.model_validate(p) for p in payments]
