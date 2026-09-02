"""Authentication business logic — phone OTP verification + JWT issuance.

Depends on the :class:`SmsVerifier` interface and the user service, not on any
concrete provider, keeping it testable and provider-agnostic.

**The rider names their fleet; we never search for it.** A phone number is
unique per tenant, not globally — one rider may legitimately work for two fleets
— so a number alone no longer identifies an account. The fleet code (the
tenant's slug, delivered by the link or QR their fleet sends when onboarding
them) resolves the tenant *before* the first query runs.

That ordering is the whole design. The alternative — take the phone, find every
fleet it belongs to, let the rider choose — needs a privileged read of ``users``
across tenants, which is the one table row-level security most exists to
protect, and it tells anyone who asks which fleets a given number works for.
Naming the fleet costs a stored string in the app and gives up neither.

Omit the code and the founding tenant answers, so a deployment with one fleet —
and the app builds already in the field — carry on unchanged.
"""
from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import create_access_token
from app.core.tenancy import DEFAULT_TENANT_ID, bind_tenant, bypass_tenant_scope
from app.modules.auth.schemas import AuthResponse
from app.modules.tenants.repository import TenantRepository
from app.modules.users.schemas import UserRead
from app.modules.users.service import UserService
from app.providers.sms.base import SmsVerifier


class AuthService:
    def __init__(
        self,
        *,
        sms: SmsVerifier,
        users: UserService,
        tenants: TenantRepository,
        settings: Settings,
    ) -> None:
        self._sms = sms
        self._users = users
        self._tenants = tenants
        self._settings = settings

    async def request_otp(self, phone: str, fleet: str | None = None) -> None:
        """Send a code.

        The fleet is resolved here as well as at verification, so a bad code is
        rejected before an SMS is paid for — and so the two calls cannot
        disagree about which fleet is being signed into.
        """
        await self._resolve_tenant(fleet)
        await self._sms.send_code(phone)

    async def verify_otp(
        self, phone: str, code: str, fleet: str | None = None
    ) -> AuthResponse:
        await self._resolve_tenant(fleet)
        if not await self._sms.check_code(phone, code):
            raise UnauthorizedError("Invalid verification code.")
        # Everything below reads and writes inside the resolved fleet: the same
        # number at another fleet is a different account and is not visible here.
        user = await self._users.get_or_create_by_phone(phone)
        # A suspended account gets no new token. This is the front door for both
        # roles; the rider-specific gates (go online, accept an offer) and the
        # booking gate still matter because they catch a token minted *before*
        # the ban, which stays valid until it expires on its own.
        if user.is_banned:
            raise ForbiddenError(
                "This account is suspended. Contact support.",
                details={"reason": "banned"},
            )
        token = create_access_token(
            subject=str(user.id),
            settings=self._settings,
            tenant_id=user.tenant_id,
        )
        return AuthResponse(access_token=token, user=UserRead.model_validate(user))

    async def _resolve_tenant(self, fleet: str | None) -> None:
        """Bind the fleet this sign-in belongs to, or fail.

        An unknown code is refused with the same message a wrong one gets: a
        caller must not be able to discover which fleets exist by watching which
        slugs answer differently. That matters more here than it looks — a
        tenant slug is also a console subdomain, so enumerating them maps our
        entire customer list.
        """
        if fleet is None:
            # No code given: the founding tenant, which is what a single-fleet
            # deployment and every app build already in the field expect.
            bind_tenant(DEFAULT_TENANT_ID)
            return
        with bypass_tenant_scope():
            tenant = await self._tenants.get_by_slug(fleet)
        if tenant is None:
            raise UnauthorizedError("That fleet code is not recognised.")
        bind_tenant(tenant.id)
