"""Data-access layer for payouts."""
from __future__ import annotations

import uuid

from sqlalchemy import exists, func, select

from app.core.repository import BaseRepository
from app.modules.enums import PayoutStatus
from app.modules.payouts.models import Payout


class PayoutRepository(BaseRepository[Payout]):
    model = Payout

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> list[Payout]:
        result = await self.session.execute(
            select(Payout)
            .where(Payout.user_id == user_id)
            .order_by(Payout.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def withdrawn_total(self, user_id: uuid.UUID) -> float:
        """Sum of everything withdrawn or in flight — failed payouts return
        the money to the balance, so they don't count."""
        result = await self.session.execute(
            select(func.coalesce(func.sum(Payout.amount), 0.0)).where(
                Payout.user_id == user_id, Payout.status != PayoutStatus.FAILED
            )
        )
        return float(result.scalar_one())

    async def has_pending(self, user_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            select(
                exists().where(
                    Payout.user_id == user_id, Payout.status == PayoutStatus.PENDING
                )
            )
        )
        return bool(result.scalar())

    async def get_by_reference(self, reference: str) -> Payout | None:
        result = await self.session.execute(
            select(Payout).where(Payout.provider_ref == reference)
        )
        return result.scalar_one_or_none()
