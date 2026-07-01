"""Data-access layer for payments."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.payments.models import Payment


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    async def list_for_delivery(self, delivery_id: uuid.UUID) -> list[Payment]:
        result = await self.session.execute(
            select(Payment).where(Payment.delivery_id == delivery_id)
        )
        return list(result.scalars().all())
