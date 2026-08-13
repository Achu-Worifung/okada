"""Seller-dashboard business logic: signup and login.

Password handling reuses the developer portal's PBKDF2 helpers
(:mod:`app.modules.developers.security`) — same scheme, same OWASP-scale cost —
so there is one hashing implementation in the codebase, not two.
"""
from __future__ import annotations

from datetime import UTC, datetime

import anyio.to_thread

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.core.security import SCOPE_SELLER, create_access_token
from app.modules.developers.security import (
    dummy_verify,
    hash_password,
    verify_password,
)
from app.modules.email.schemas import VerificationSentResponse
from app.modules.email.service import EmailVerificationService
from app.modules.enums import EmailAudience, UserRole
from app.modules.sellers.models import SellerAccount
from app.modules.sellers.repository import SellerAccountRepository
from app.modules.sellers.schemas import (
    PasswordChange,
    SellerAuthResponse,
    SellerProfileUpdate,
    SellerRead,
    normalise_email,
)
from app.modules.stores.service import StoreService
from app.modules.users.models import User, synthetic_phone
from app.modules.users.repository import UserRepository

_BAD_CREDENTIALS = "Email or password is incorrect."


class SellerService:
    def __init__(
        self,
        *,
        accounts: SellerAccountRepository,
        users: UserRepository,
        stores: StoreService,
        verifications: EmailVerificationService,
        settings: Settings,
    ) -> None:
        self._accounts = accounts
        self._users = users
        self._stores = stores
        self._verifications = verifications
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
                phone=synthetic_phone("seller_"),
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
        # Best-effort, no cooldown: see DeveloperService.register — a mail
        # provider outage must not cost someone the store they just created.
        await self._verifications.send_verification(
            audience=EmailAudience.SELLER,
            account_id=account.id,
            email=account.email,
            display_name=store_name,
            enforce_cooldown=False,
            best_effort=True,
        )
        return self._authenticated(account)

    # -- email verification ------------------------------------------------

    async def resend_verification(
        self, account: SellerAccount
    ) -> VerificationSentResponse:
        """Mail a fresh link, retiring any still outstanding."""
        if account.email_verified_at is not None:
            raise ValidationError("This email is already confirmed.")
        store = await self._stores.get_for_seller(account.id)
        await self._verifications.send_verification(
            audience=EmailAudience.SELLER,
            account_id=account.id,
            email=account.email,
            display_name=store.name,
        )
        return VerificationSentResponse(
            email=account.email,
            expires_in_hours=self._settings.email_verification_ttl_hours,
        )

    async def confirm_email(self, token: str) -> SellerAccount:
        """Spend a confirmation link and mark the seller verified.

        Public, for the same reason the developer portal's is: the link is
        opened wherever the mail was read.
        """
        consumed = await self._verifications.consume(EmailAudience.SELLER, token)
        account = await self._accounts.get(consumed.account_id)
        if account is None:
            raise NotFoundError("That account no longer exists.")

        if account.email_verified_at is not None:
            # A second click, or a mail client that pre-fetched the link — the
            # account is verified either way.
            return account
        if consumed.already_used:
            raise ValidationError(
                "That link has already been used. A newer one was sent to your "
                "inbox — open that instead."
            )
        if account.email != consumed.email:
            raise ValidationError(
                "This link was sent to a different address than the one on the "
                "account. Ask for a new one from your dashboard."
            )

        account.email_verified_at = datetime.now(UTC)
        await self._accounts.session.flush()
        store = await self._stores.get_for_seller(account.id)
        await self._verifications.send_verified_notice(
            audience=EmailAudience.SELLER,
            email=account.email,
            display_name=store.name,
        )
        return account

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

        if account.is_suspended:
            raise UnauthorizedError("This account has been suspended.")

        account.last_login_at = datetime.now(UTC)
        return self._authenticated(account)

    # -- self-service profile --------------------------------------------

    async def update_profile(
        self, account: SellerAccount, payload: SellerProfileUpdate
    ) -> SellerAccount:
        data = payload.model_dump(exclude_unset=True)
        if "email" in data and data["email"] is not None:
            new_email = normalise_email(data["email"])
            if new_email != account.email:
                existing = await self._accounts.get_by_email(new_email)
                if existing is not None:
                    raise ConflictError("An account with that email already exists.")
                account.email = new_email
        if "phone" in data:
            account.phone = data["phone"]
        return account

    async def change_password(
        self, account: SellerAccount, payload: PasswordChange
    ) -> None:
        stored = account.password_hash
        if not await anyio.to_thread.run_sync(
            lambda: verify_password(payload.current_password, stored)
        ):
            raise ValidationError("Your current password is incorrect.")
        account.password_hash = await self._hash(payload.new_password)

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
