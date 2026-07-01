"""Data-access layer for saved places."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.places.models import SavedPlace


class SavedPlaceRepository(BaseRepository[SavedPlace]):
    model = SavedPlace

    async def list_for_user(self, user_id: uuid.UUID) -> list[SavedPlace]:
        result = await self.session.execute(
            select(SavedPlace)
            .where(SavedPlace.user_id == user_id)
            .order_by(SavedPlace.created_at.desc())
        )
        return list(result.scalars().all())
