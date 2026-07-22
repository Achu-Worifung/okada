"""Data-access layer for saved payment methods."""
from __future__ import annotations

import uuid

from sqlalchemy import select, update

from app.core.repository import BaseRepository
from app.modules.payment_methods.models import SavedPaymentMethod


class SavedPaymentMethodRepository(BaseRepository[SavedPaymentMethod]):
    model = SavedPaymentMethod

    async def list_for_user(self, user_id: uuid.UUID) -> list[SavedPaymentMethod]:
        result = await self.session.execute(
            select(SavedPaymentMethod)
            .where(SavedPaymentMethod.user_id == user_id)
            .order_by(
                SavedPaymentMethod.is_default.desc(),
                SavedPaymentMethod.created_at.desc(),
            )
        )
        return list(result.scalars().all())

    async def get_for_user(
        self, method_id: uuid.UUID, user_id: uuid.UUID
    ) -> SavedPaymentMethod | None:
        """The method only if it belongs to ``user_id`` — None otherwise, so
        callers 404 without leaking that another user's method exists."""
        method = await self.get(method_id)
        if method is None or method.user_id != user_id:
            return None
        return method

    async def clear_default(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(SavedPaymentMethod)
            .where(
                SavedPaymentMethod.user_id == user_id,
                SavedPaymentMethod.is_default.is_(True),
            )
            .values(is_default=False)
        )
