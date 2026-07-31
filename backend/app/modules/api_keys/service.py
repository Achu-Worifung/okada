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

    async def create_service_account(self, label: str) -> User:
        """The ``User`` a partner's keys authenticate as, and that owns its
        deliveries. One per partner — the developer portal creates it at
        signup and shares it across every key on the account."""
        return await self._users.add(
            User(
                # A synthetic, unique identity for the phone-unique users table —
                # a partner logs in with an API key, never a phone number.
                phone=f"api_{secrets.token_hex(7)}",
                name=label,
                role=UserRole.SENDER,
                avatar_initial=(label.strip()[:1].upper() or None),
            )
        )

    async def issue(
        self,
        *,
        label: str,
        webhook_url: str | None = None,
        user_id: uuid.UUID | None = None,
        account_id: uuid.UUID | None = None,
    ) -> ApiKeyIssuedResponse:
        """Mint a key. Returns the raw secret once — it is never readable again.

        Pass ``user_id`` to hang the key off an existing partner service account
        (the developer portal does, so a partner's keys share one identity);
        omit it and a fresh service account is created for this key alone.
        """
        if user_id is None:
            user_id = (await self.create_service_account(label)).id

        raw, prefix = generate_key()
        webhook_secret = generate_secret() if webhook_url else None
        api_key = ApiKey(
            user_id=user_id,
            account_id=account_id,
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
