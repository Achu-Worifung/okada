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

    async def list_by_reference(self, reference: str) -> list[Payment]:
        """Payments carrying a given provider reference (the Paystack tx ref) —
        the lookup the settlement webhook reconciles against."""
        result = await self.session.execute(
            select(Payment).where(Payment.provider_ref == reference)
        )
        return list(result.scalars().all())
