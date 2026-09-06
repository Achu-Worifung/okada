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
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    UnauthorizedError,
    ValidationError,
)
from app.core.tenancy import (
    DEFAULT_TENANT_ID,
    bind_tenant,
    bypass_tenant_scope,
    rebind_transaction_tenant,
)
from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.schemas import ApiKeyIssuedResponse
from app.modules.api_keys.service import ApiKeyService
from app.modules.email.schemas import VerificationSentResponse
from app.modules.email.service import EmailVerificationService
from app.modules.enums import EmailAudience
from app.modules.fleet.models import FleetUser
from app.modules.fleet.repository import FleetUserRepository
from app.modules.fleet.schemas import (
    FleetAuthResponse,
    FleetUserRead,
    normalise_email,
)
from app.modules.fleet.security import (
    dummy_verify,
    hash_password,
    verify_password,
)
from app.modules.fleet.session_service import FleetSessionService
from app.modules.tenants.repository import TenantRepository

_BAD_CREDENTIALS = "Email or password is incorrect."


class FleetUserService:
    def __init__(
        self,
        *,
        accounts: FleetUserRepository,
        keys: ApiKeyRepository,
        api_keys: ApiKeyService,
        verifications: EmailVerificationService,
        sessions: FleetSessionService,
        tenants: TenantRepository,
        settings: Settings,
    ) -> None:
        self._accounts = accounts
        self._keys = keys
        self._api_keys = api_keys
        self._verifications = verifications
        self._sessions = sessions
        self._tenants = tenants
        self._settings = settings

    # -- accounts ---------------------------------------------------------

    async def register(
        self, *, email: str, password: str, company: str
    ) -> FleetAuthResponse:
        email = normalise_email(email)
        if await self._accounts.get_by_email(email) is not None:
            raise ConflictError("An account with that email already exists.")

        # The partner identity every key on this account will authenticate as,
        # and the owner of every delivery booked against it.
        partner = await self._api_keys.create_service_account(company)
        account = await self._accounts.add(
            FleetUser(
                email=email,
                password_hash=await self._hash(password),
                company=company,
                user_id=partner.id,
            )
        )
        # Best-effort, and no cooldown check: this is the first link, and a mail
        # provider having a bad minute must not cost someone the account they
        # just created. They can ask for it again from the dashboard.
        await self._verifications.send_verification(
            audience=EmailAudience.FLEET,
            account_id=account.id,
            email=account.email,
            display_name=account.company,
            enforce_cooldown=False,
            best_effort=True,
        )
        return await self._authenticated(account)

    # -- email verification ------------------------------------------------

    async def resend_verification(
        self, account: FleetUser
    ) -> VerificationSentResponse:
        """Mail a fresh link, retiring any still outstanding."""
        if account.email_verified_at is not None:
            raise ValidationError("This email is already confirmed.")
        await self._verifications.send_verification(
            audience=EmailAudience.FLEET,
            account_id=account.id,
            email=account.email,
            display_name=account.company,
        )
        return VerificationSentResponse(
            email=account.email,
            expires_in_hours=self._settings.email_verification_ttl_hours,
        )

    async def confirm_email(self, token: str) -> FleetUser:
        """Spend a confirmation link and mark the account verified.

        Public — the link is opened by a browser that has no session, and
        requiring one would strand anyone who confirms on a different device
        from the one they signed up on.
        """
        consumed = await self._verifications.consume(EmailAudience.FLEET, token)
        account = await self._accounts.get(consumed.account_id)
        if account is None:
            raise NotFoundError("That account no longer exists.")

        if account.email_verified_at is not None:
            # A second click, or a mail client that pre-fetched the link. The
            # account is verified either way, so this is success, not an error.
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
        await self._verifications.send_verified_notice(
            audience=EmailAudience.FLEET,
            email=account.email,
            display_name=account.company,
        )
        return account

    async def _resolve_tenant(self, fleet: str | None) -> None:
        """Bind the fleet this sign-in is for, before the account lookup runs.

        ``fleet_users`` is scoped by ``current_tenant_id`` and an unauthenticated
        request carries none, so without this every login is answered against the
        founding tenant — an owner provisioned onto their own fleet could never
        get in. The console proxy passes the tenant slug from the subdomain; the
        apex passes nothing and still means the founding tenant, so the developer
        portal and single-fleet installs are unchanged.

        An unknown slug fails exactly like a wrong password: the set of live
        fleet subdomains is also our customer list, and it must not be
        enumerable by watching which slugs answer differently.
        """
        if fleet is None:
            bind_tenant(DEFAULT_TENANT_ID)
            await rebind_transaction_tenant(
                self._accounts.session, DEFAULT_TENANT_ID
            )
            return
        with bypass_tenant_scope():
            tenant = await self._tenants.get_by_slug(fleet)
        if tenant is None:
            raise UnauthorizedError(_BAD_CREDENTIALS)
        bind_tenant(tenant.id)
        # The context var alone is not enough: the transaction's RLS GUC was
        # pinned to the default tenant when ``get_by_slug`` opened it above, so
        # the ``fleet_users`` read and the ``fleet_sessions`` insert that follow
        # would still be judged against the wrong tenant on PostgreSQL.
        await rebind_transaction_tenant(self._accounts.session, tenant.id)

    async def login(
        self, *, email: str, password: str, fleet: str | None = None
    ) -> FleetAuthResponse:
        await self._resolve_tenant(fleet)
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
        return await self._authenticated(account)

    # -- password reset -----------------------------------------------------

    async def request_password_reset(
        self, *, email: str, fleet: str | None = None
    ) -> None:
        """Start a reset, if the address belongs to an account here.

        Always completes the same way from the caller's point of view — see
        ``PasswordResetRequest``'s own docstring. Whether an address has an
        account, and whether a reset was already asked for in the last few
        minutes, are both things this must never let a caller distinguish.
        """
        await self._resolve_tenant(fleet)
        account = await self._accounts.get_by_email(normalise_email(email))
        if account is None:
            return
        try:
            await self._verifications.send_password_reset(
                account_id=account.id,
                email=account.email,
                display_name=account.company,
                console_base_url=self._console_base_url(fleet),
            )
        except RateLimitedError:
            # Asked twice in a hurry. The first link is still good.
            pass

    async def confirm_password_reset(
        self, *, token: str, new_password: str
    ) -> FleetAuthResponse:
        """Spend a reset link, set a new password, and sign the account in.

        Ends every other session this account holds — the same reasoning as
        ``MemberService.set_role``'s re-issue: a password reset is exactly the
        moment a session someone else is holding must not survive it.
        """
        consumed = await self._verifications.consume(
            EmailAudience.FLEET_PASSWORD_RESET, token
        )
        account = await self._accounts.get(consumed.account_id)
        if account is None:
            raise NotFoundError("That account no longer exists.")
        if consumed.already_used:
            raise ValidationError(
                "That reset link has already been used. Ask for a new one."
            )
        if account.email != consumed.email:
            raise ValidationError(
                "This link was sent to a different address than the one on the "
                "account. Ask for a new one."
            )

        account.password_hash = await self._hash(new_password)
        await self._sessions.revoke_all_for_user(account.id)
        await self._accounts.session.flush()
        return await self._authenticated(account)

    def _console_base_url(self, fleet: str | None) -> str:
        """Where a reset link should land: the fleet's own subdomain on a
        multi-tenant deployment, the site's own base otherwise (mirrors
        ``TenantProvisioningService._console_url_hint``).

        Not a cosmetic choice — the session a confirmed reset creates is a
        ``__Host-`` cookie with no ``Domain`` attribute, so it can only be set
        from, and is only useful on, that exact host. A link to the wrong one
        would confirm a working password against a session nobody can use.
        """
        domain = self._settings.console_base_domain
        if fleet and domain:
            return f"https://{fleet}.{domain}"
        return self._settings.web_base_url.rstrip("/")

    # -- keys -------------------------------------------------------------

    async def list_keys(
        self, account: FleetUser, *, limit: int, offset: int
    ) -> list[ApiKey]:
        return await self._keys.list_for_account(
            account.id, limit=limit, offset=offset
        )

    async def issue_key(
        self, account: FleetUser, *, label: str, webhook_url: str | None
    ) -> ApiKeyIssuedResponse:
        # The one thing a confirmed address is actually load-bearing for. Signup,
        # sign-in, billing and the activity view all stay open — walling a new
        # partner out of their own dashboard teaches them nothing — but a live
        # credential that can spend money is not issued to an address nobody has
        # answered.
        if (
            self._settings.email_verification_enforced
            and account.email_verified_at is None
        ):
            raise ForbiddenError(
                "Confirm your email before minting a key. Check "
                f"{account.email} for the link, or send yourself a new one."
            )
        return await self._api_keys.issue(
            label=label,
            webhook_url=webhook_url,
            user_id=account.user_id,
            account_id=account.id,
        )

    async def revoke_key(
        self, account: FleetUser, key_id: uuid.UUID
    ) -> ApiKey:
        key = await self._owned(account, key_id)
        if key.revoked_at is None:
            key.revoked_at = datetime.now(UTC)
        return key

    async def set_webhook(
        self, account: FleetUser, key_id: uuid.UUID, url: str | None
    ) -> tuple[ApiKey, str | None]:
        """Point (or clear) one key's callback. Returns the key and, when a URL
        was set, the freshly rotated signing secret."""
        key = await self._owned(account, key_id)
        secret = await self._api_keys.set_webhook(key, url)
        return key, secret

    async def _owned(
        self, account: FleetUser, key_id: uuid.UUID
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

    async def _authenticated(
        self,
        account: FleetUser,
        *,
        user_agent: str | None = None,
        ip: str | None = None,
    ) -> FleetAuthResponse:
        """Sign someone in.

        Returns an opaque session token, not a JWT. The browser cannot read
        anything out of it, and an owner can end it — neither of which was true
        of the thirty-day, non-revocable claim it replaces.
        """
        token = await self._sessions.issue(account, user_agent=user_agent, ip=ip)
        return FleetAuthResponse(
            access_token=token,
            user=FleetUserRead.model_validate(account),
        )
