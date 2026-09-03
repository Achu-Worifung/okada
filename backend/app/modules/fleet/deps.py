"""Developer-portal authentication: resolve a session JWT to its account.

Separate from :func:`app.core.security.get_current_user_id` by the token's
``scope`` claim — a sender's app session cannot manage API keys, and a portal
session cannot book deliveries as a person.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.core.ratelimit import rate_limit
from app.core.security import DbSession
from app.modules.api_keys.deps import get_api_key_service
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.service import ApiKeyService
from app.modules.email.deps import EmailVerificationServiceDep
from app.modules.fleet.models import FleetSession, FleetUser
from app.modules.fleet.repository import FleetUserRepository
from app.modules.fleet.service import FleetUserService
from app.modules.fleet.session_service import FleetSessionService

# A distinct scheme so the OpenAPI docs list the portal session separately from
# both the mobile JWT and the partner API key.
_bearer = HTTPBearer(auto_error=False, scheme_name="DeveloperSession")


def get_fleet_user_service(
    session: DbSession,
    api_keys: Annotated[ApiKeyService, Depends(get_api_key_service)],
    verifications: EmailVerificationServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> FleetUserService:
    return FleetUserService(
        accounts=FleetUserRepository(session),
        keys=ApiKeyRepository(session),
        api_keys=api_keys,
        verifications=verifications,
        sessions=FleetSessionService(session),
        settings=settings,
    )


FleetUserServiceDep = Annotated[FleetUserService, Depends(get_fleet_user_service)]


async def get_current_fleet_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
) -> FleetSession:
    """Resolve the console session behind this request.

    ``resolve`` binds the tenant from the token before it queries, so everything
    downstream — including this request's own session lookup — is already scoped
    to one fleet.
    """
    if credentials is None:
        raise UnauthorizedError("Sign in to continue.")
    record = await FleetSessionService(session).resolve(credentials.credentials)
    if record is None:
        # Expired, revoked, malformed and unknown are one answer on purpose: a
        # caller learns whether their token works, and nothing else.
        raise UnauthorizedError("This session is no longer valid. Sign in again.")
    return record


CurrentFleetSession = Annotated[FleetSession, Depends(get_current_fleet_session)]


async def get_current_fleet_user(
    record: CurrentFleetSession,
    session: DbSession,
) -> FleetUser:
    account = await FleetUserRepository(session).get(record.fleet_user_id)
    if account is None:
        # The account was deleted while a session was still live.
        raise UnauthorizedError("This account no longer exists.")
    return account


CurrentFleetUser = Annotated[FleetUser, Depends(get_current_fleet_user)]

# Brute-force protection on the credential endpoints, per client IP. Fail-open
# without Redis, like every other limiter here.
developer_auth_rate_limit = rate_limit(
    "developer_auth", "developer_auth_limit", "developer_auth_window_s"
)
