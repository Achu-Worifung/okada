"""Data access for device push tokens."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.notifications.models import DeviceToken


class DeviceTokenRepository(BaseRepository[DeviceToken]):
    model = DeviceToken

    async def tokens_for_user(self, user_id: uuid.UUID) -> list[str]:
        result = await self.session.execute(
            select(DeviceToken.token).where(DeviceToken.user_id == user_id)
        )
        return [row[0] for row in result.all()]

    async def upsert(
        self, user_id: uuid.UUID, token: str, platform: str
    ) -> DeviceToken:
        """Register (or re-home) a token. A token belongs to exactly one user."""
        result = await self.session.execute(
            select(DeviceToken).where(DeviceToken.token == token)
        )
        existing = result.scalar_one_or_none()
        if existing is not None:
            existing.user_id = user_id
            existing.platform = platform
            await self.session.flush()
            return existing
        return await self.add(
            DeviceToken(user_id=user_id, token=token, platform=platform)
        )
