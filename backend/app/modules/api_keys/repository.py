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

    async def list_for_account(
        self, account_id: uuid.UUID, *, limit: int = 50, offset: int = 0
    ) -> list[ApiKey]:
        """Every key a developer account owns, newest first (revoked included, so
        the portal can show what was rotated out and when)."""
        result = await self.session.execute(
            select(ApiKey)
            .where(ApiKey.account_id == account_id)
            .order_by(ApiKey.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(result.scalars().all())

    async def get_for_account(
        self, key_id: uuid.UUID, account_id: uuid.UUID
    ) -> ApiKey | None:
        """One key, only if this account owns it — the portal's authorisation check."""
        result = await self.session.execute(
            select(ApiKey).where(
                ApiKey.id == key_id, ApiKey.account_id == account_id
            )
        )
        return result.scalar_one_or_none()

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
