"""HTTP routes for authentication."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.config import Settings, get_settings
from app.core.deps import SmsVerifierDep
from app.core.ratelimit import otp_request_rate_limit, otp_verify_rate_limit
from app.core.security import DbSession
from app.modules.auth.schemas import AuthResponse, OtpRequest, OtpVerify
from app.modules.auth.service import AuthService
from app.modules.tenants.repository import TenantRepository
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService

router = APIRouter(prefix="/auth", tags=["auth"])


def get_auth_service(
    session: DbSession,
    sms: SmsVerifierDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthService:
    users = UserService(UserRepository(session))
    return AuthService(
        sms=sms,
        users=users,
        tenants=TenantRepository(session),
        settings=settings,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


@router.post(
    "/otp/request",
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(otp_request_rate_limit)],
)
async def request_otp(payload: OtpRequest, service: AuthServiceDep) -> dict[str, str]:
    await service.request_otp(payload.phone, payload.fleet)
    return {"status": "code_sent"}


@router.post(
    "/otp/verify",
    response_model=AuthResponse,
    dependencies=[Depends(otp_verify_rate_limit)],
)
async def verify_otp(payload: OtpVerify, service: AuthServiceDep) -> AuthResponse:
    return await service.verify_otp(payload.phone, payload.code, payload.fleet)
