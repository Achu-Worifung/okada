"""Seller-dashboard business logic: signup and login.

Password handling reuses the developer portal's PBKDF2 helpers
(:mod:`app.modules.developers.security`) — same scheme, same OWASP-scale cost —
so there is one hashing implementation in the codebase, not two.
"""
from __future__ import annotations

import secrets
from datetime import UTC, datetime

import anyio.to_thread

from app.core.config import Settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.security import SCOPE_SELLER, create_access_token
from app.modules.developers.security import (
    dummy_verify,
    hash_password,
    verify_password,
)
from app.modules.enums import UserRole
from app.modules.sellers.models import SellerAccount
from app.modules.sellers.repository import SellerAccountRepository
from app.modules.sellers.schemas import (
    SellerAuthResponse,
    SellerRead,
    normalise_email,
)
from app.modules.stores.service import StoreService
from app.modules.users.models import User
from app.modules.users.repository import UserRepository

_BAD_CREDENTIALS = "Email or password is incorrect."


class SellerService:
    def __init__(
        self,
        *,
        accounts: SellerAccountRepository,
        users: UserRepository,
        stores: StoreService,
        settings: Settings,
    ) -> None:
        self._accounts = accounts
        self._users = users
        self._stores = stores
        self._settings = settings

    async def register(
        self, *, email: str, password: str, store_name: str
    ) -> SellerAuthResponse:
        email = normalise_email(email)
        if await self._accounts.get_by_email(email) is not None:
            raise ConflictError("An account with that email already exists.")

        # A stable platform identity for the store (see SellerAccount.user_id).
        # A seller signs in with email + password, never a phone, so the phone is
        # a synthetic unique value like the partner service accounts use.
        user = await self._users.add(
            User(
                phone=f"seller_{secrets.token_hex(7)}",
                name=store_name,
                role=UserRole.SENDER,
                avatar_initial=(store_name.strip()[:1].upper() or None),
            )
        )
        account = await self._accounts.add(
            SellerAccount(
                email=email,
                password_hash=await self._hash(password),
                user_id=user.id,
            )
        )
        # Land the seller on a dashboard with a store already created.
        await self._stores.create_for_seller(account.id, name=store_name)
        return self._authenticated(account)

    async def login(self, *, email: str, password: str) -> SellerAuthResponse:
        account = await self._accounts.get_by_email(normalise_email(email))
        if account is None:
            # Spend the same time as a real verification so a missing account is
            # indistinguishable from a wrong password.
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

    # -- internals --------------------------------------------------------

    @property
    def _iterations(self) -> int:
        # Reuse the developer portal's tuned cost (lowered in tests for speed).
        return self._settings.developer_password_iterations

    async def _hash(self, password: str) -> str:
        return await anyio.to_thread.run_sync(
            lambda: hash_password(password, iterations=self._iterations)
        )

    def _authenticated(self, account: SellerAccount) -> SellerAuthResponse:
        token = create_access_token(
            subject=str(account.id),
            settings=self._settings,
            scope=SCOPE_SELLER,
        )
        return SellerAuthResponse(
            access_token=token,
            seller=SellerRead.model_validate(account),
        )
