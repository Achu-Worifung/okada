"""Developer-portal business logic: signup, login and key management.

Key operations delegate to :class:`~app.modules.api_keys.service.ApiKeyService`
— the portal is a second, self-serve front door onto the same issuing code the
admin endpoints use, not a parallel implementation of it. What it adds is
ownership: a key is only visible or mutable through the account that minted it.
"""
from __future__ import annotations

import uuid
from datetime import UTC, datetime

import anyio.to_thread

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, UnauthorizedError
from app.core.security import SCOPE_DEVELOPER, create_access_token
from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.schemas import ApiKeyIssuedResponse
from app.modules.api_keys.service import ApiKeyService
from app.modules.developers.models import DeveloperAccount
from app.modules.developers.repository import DeveloperAccountRepository
from app.modules.developers.schemas import (
    DeveloperAuthResponse,
    DeveloperRead,
    normalise_email,
)
from app.modules.developers.security import (
    dummy_verify,
    hash_password,
    verify_password,
)

_BAD_CREDENTIALS = "Email or password is incorrect."


class DeveloperService:
    def __init__(
        self,
        *,
        accounts: DeveloperAccountRepository,
        keys: ApiKeyRepository,
        api_keys: ApiKeyService,
        settings: Settings,
    ) -> None:
        self._accounts = accounts
        self._keys = keys
        self._api_keys = api_keys
        self._settings = settings

    # -- accounts ---------------------------------------------------------

    async def register(
        self, *, email: str, password: str, company: str
    ) -> DeveloperAuthResponse:
        email = normalise_email(email)
        if await self._accounts.get_by_email(email) is not None:
            raise ConflictError("An account with that email already exists.")

        # The partner identity every key on this account will authenticate as,
        # and the owner of every delivery booked against it.
        partner = await self._api_keys.create_service_account(company)
        account = await self._accounts.add(
            DeveloperAccount(
                email=email,
                password_hash=await self._hash(password),
                company=company,
                user_id=partner.id,
            )
        )
        return self._authenticated(account)

    async def login(self, *, email: str, password: str) -> DeveloperAuthResponse:
        account = await self._accounts.get_by_email(normalise_email(email))
        if account is None:
            # Spend the same time as a real verification so a missing account
            # is indistinguishable from a wrong password.
            await anyio.to_thread.run_sync(
                lambda: dummy_verify(password, iterations=self._iterations)
            )
            raise UnauthorizedError(_BAD_CREDENTIALS)

        stored = account.password_hash
        if not await anyio.to_thread.run_sync(
            lambda: verify_password(password, stored)
        ):
            raise UnauthorizedError(_BAD_CREDENTIALS)

        account.last_login_at = datetime.now(UTC)
        return self._authenticated(account)

    # -- keys -------------------------------------------------------------

    async def list_keys(
        self, account: DeveloperAccount, *, limit: int, offset: int
    ) -> list[ApiKey]:
        return await self._keys.list_for_account(
            account.id, limit=limit, offset=offset
        )

    async def issue_key(
        self, account: DeveloperAccount, *, label: str, webhook_url: str | None
    ) -> ApiKeyIssuedResponse:
        return await self._api_keys.issue(
            label=label,
            webhook_url=webhook_url,
            user_id=account.user_id,
            account_id=account.id,
        )

    async def revoke_key(
        self, account: DeveloperAccount, key_id: uuid.UUID
    ) -> ApiKey:
        key = await self._owned(account, key_id)
        if key.revoked_at is None:
            key.revoked_at = datetime.now(UTC)
        return key

    async def set_webhook(
        self, account: DeveloperAccount, key_id: uuid.UUID, url: str | None
    ) -> tuple[ApiKey, str | None]:
        """Point (or clear) one key's callback. Returns the key and, when a URL
        was set, the freshly rotated signing secret."""
        key = await self._owned(account, key_id)
        secret = await self._api_keys.set_webhook(key, url)
        return key, secret

    async def _owned(
        self, account: DeveloperAccount, key_id: uuid.UUID
    ) -> ApiKey:
        key = await self._keys.get_for_account(key_id, account.id)
        if key is None:
            # 404 rather than 403: a key on someone else's account should not be
            # confirmed to exist.
            raise NotFoundError("API key not found.")
        return key

    # -- internals --------------------------------------------------------

    @property
    def _iterations(self) -> int:
        return self._settings.developer_password_iterations

    async def _hash(self, password: str) -> str:
        return await anyio.to_thread.run_sync(
            lambda: hash_password(password, iterations=self._iterations)
        )

    def _authenticated(self, account: DeveloperAccount) -> DeveloperAuthResponse:
        token = create_access_token(
            subject=str(account.id),
            settings=self._settings,
            scope=SCOPE_DEVELOPER,
        )
        return DeveloperAuthResponse(
            access_token=token,
            developer=DeveloperRead.model_validate(account),
        )
