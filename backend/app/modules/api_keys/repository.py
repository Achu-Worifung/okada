"""Data access for API keys."""
from __future__ import annotations

import uuid

from sqlalchemy import select

from app.core.repository import BaseRepository
from app.modules.api_keys.models import ApiKey


class ApiKeyRepository(BaseRepository[ApiKey]):
    model = ApiKey

    async def get_active_by_hash(self, key_hash: str) -> ApiKey | None:
        """The non-revoked key matching this hash, or ``None``."""
        result = await self.session.execute(
            select(ApiKey).where(
                ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None)
            )
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, limit: int = 50, offset: int = 0) -> list[ApiKey]:
        result = await self.session.execute(
            select(ApiKey).order_by(ApiKey.created_at.desc()).limit(limit).offset(offset)
        )
        return list(result.scalars().all())

    async def get_active_webhook_for_user(self, user_id: uuid.UUID) -> ApiKey | None:
        """A non-revoked key for this partner that has a webhook configured."""
        result = await self.session.execute(
            select(ApiKey).where(
                ApiKey.user_id == user_id,
                ApiKey.revoked_at.is_(None),
                ApiKey.webhook_url.is_not(None),
            )
        )
        return result.scalars().first()
