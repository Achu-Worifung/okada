"""Business logic for issuing, listing, revoking and configuring API keys."""
from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from app.core.exceptions import NotFoundError
from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.schemas import ApiKeyIssuedResponse
from app.modules.api_keys.security import generate_key, generate_secret, hash_key
from app.modules.enums import UserRole
from app.modules.users.models import User
from app.modules.users.repository import UserRepository


class ApiKeyService:
    def __init__(
        self, repository: ApiKeyRepository, users: UserRepository
    ) -> None:
        self._repository = repository
        self._users = users

    async def issue(
        self, *, label: str, webhook_url: str | None = None
    ) -> ApiKeyIssuedResponse:
        """Create a partner service-account + key. Returns the raw secret once."""
        partner = User(
            # A synthetic, unique identity for the phone-unique users table — a
            # partner logs in with an API key, never a phone number.
            phone=f"api_{secrets.token_hex(7)}",
            name=label,
            role=UserRole.SENDER,
            avatar_initial=(label.strip()[:1].upper() or None),
        )
        partner = await self._users.add(partner)

        raw, prefix = generate_key()
        webhook_secret = generate_secret() if webhook_url else None
        api_key = ApiKey(
            user_id=partner.id,
            label=label,
            key_prefix=prefix,
            key_hash=hash_key(raw),
            webhook_url=webhook_url,
            webhook_secret=webhook_secret,
        )
        api_key = await self._repository.add(api_key)
        return ApiKeyIssuedResponse(
            id=api_key.id,
            label=api_key.label,
            api_key=raw,
            key_prefix=prefix,
            webhook_url=webhook_url,
            webhook_secret=webhook_secret,
        )

    async def list(self, *, limit: int, offset: int) -> list[ApiKey]:
        return await self._repository.list_all(limit=limit, offset=offset)

    async def revoke(self, key_id: uuid.UUID) -> ApiKey:
        api_key = await self._repository.get(key_id)
        if api_key is None:
            raise NotFoundError("API key not found.")
        if api_key.revoked_at is None:
            api_key.revoked_at = datetime.now(UTC)
        return api_key

    async def set_webhook(self, api_key: ApiKey, url: str | None) -> str | None:
        """Point (or clear) a partner's webhook. Returns a fresh secret when set.

        Setting a URL rotates the signing secret so an old, possibly-leaked one
        can't keep validating; clearing the URL drops both.
        """
        api_key.webhook_url = url
        if url is None:
            api_key.webhook_secret = None
            return None
        api_key.webhook_secret = generate_secret()
        return api_key.webhook_secret
