"""Data-access layer for riders (stub)."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.riders.models import Rider


class RiderRepository(BaseRepository[Rider]):
    model = Rider

    async def get_by_user(self, user_id: uuid.UUID) -> Rider | None:
        result = await self.session.execute(select(Rider).where(Rider.user_id == user_id))
        return result.scalar_one_or_none()

    async def list_online_settled(self, before: datetime) -> list[Rider]:
        """Riders flagged online whose row was last written before ``before``.

        The cutoff skips riders who *just* flipped themselves online, whose first
        heartbeat may not have landed yet — without it the presence reconciler
        could race a rider back offline the moment they came on.
        """
        result = await self.session.execute(
            select(Rider).where(Rider.is_online.is_(True), Rider.updated_at < before)
        )
        return list(result.scalars().all())

    async def lock_by_user(self, user_id: uuid.UUID) -> Rider | None:
        """Row-lock the rider until commit, serializing concurrent withdrawals.

        ``with_for_update`` is a no-op on SQLite (tests), where the single
        connection serializes anyway.
        """
        result = await self.session.execute(
            select(Rider).where(Rider.user_id == user_id).with_for_update()
        )
        return result.scalar_one_or_none()
