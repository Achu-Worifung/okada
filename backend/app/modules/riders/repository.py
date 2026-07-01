"""Data-access layer for riders (stub)."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.riders.models import Rider


class RiderRepository(BaseRepository[Rider]):
    model = Rider

    async def get_by_user(self, user_id: uuid.UUID) -> Rider | None:
        result = await self.session.execute(select(Rider).where(Rider.user_id == user_id))
        return result.scalar_one_or_none()
