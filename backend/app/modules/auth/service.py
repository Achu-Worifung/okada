"""Authentication business logic — phone OTP verification + JWT issuance.

Depends on the :class:`SmsVerifier` interface and the user service, not on any
concrete provider, keeping it testable and provider-agnostic.
"""
from __future__ import annotations

from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import create_access_token
from app.modules.auth.schemas import AuthResponse
from app.modules.users.schemas import UserRead
from app.modules.users.service import UserService
from app.providers.sms.base import SmsVerifier


class AuthService:
    def __init__(
        self,
        *,
        sms: SmsVerifier,
        users: UserService,
        settings: Settings,
    ) -> None:
        self._sms = sms
        self._users = users
        self._settings = settings

    async def request_otp(self, phone: str) -> None:
        await self._sms.send_code(phone)

    async def verify_otp(self, phone: str, code: str) -> AuthResponse:
        if not await self._sms.check_code(phone, code):
            raise UnauthorizedError("Invalid verification code.")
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
