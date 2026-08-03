"""Data access for device push tokens and the notification inbox."""
from __future__ import annotations

import uuid

from sqlalchemy import func, select, update

from app.core.repository import BaseRepository
from app.modules.notifications.models import DeviceToken, Notification


class DeviceTokenRepository(BaseRepository[DeviceToken]):
    model = DeviceToken

    async def tokens_for_user(self, user_id: uuid.UUID) -> list[str]:
        result = await self.session.execute(
            select(DeviceToken.token).where(DeviceToken.user_id == user_id)
        )
        return [row[0] for row in result.all()]

    async def tokens_for_users(self, user_ids: list[uuid.UUID]) -> list[str]:
        if not user_ids:
            return []
        result = await self.session.execute(
            select(DeviceToken.token).where(DeviceToken.user_id.in_(user_ids))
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


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int = 50
    ) -> list[Notification]:
        result = await self.session.execute(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def unread_count(self, user_id: uuid.UUID) -> int:
        result = await self.session.execute(
            select(func.count())
            .select_from(Notification)
            .where(Notification.user_id == user_id, Notification.read.is_(False))
        )
        return int(result.scalar_one())

    async def mark_all_read(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read.is_(False))
            .values(read=True)
        )
        await self.session.flush()
