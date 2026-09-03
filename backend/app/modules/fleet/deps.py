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
from app.modules.admin.deps import AdminServiceDep
from app.modules.api_keys.deps import get_api_key_service
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.service import ApiKeyService
from app.modules.email.deps import EmailVerificationServiceDep
from app.modules.fleet.board import BoardService
from app.modules.fleet.earnings import EarningsService
from app.modules.fleet.job_exceptions import JobExceptionService
from app.modules.fleet.members import MemberService
from app.modules.fleet.models import FleetSession, FleetUser
from app.modules.fleet.repository import FleetUserRepository
from app.modules.fleet.service import FleetUserService
from app.modules.fleet.session_service import FleetSessionService
from app.modules.fleet.ws_tickets import WsTicketStore
from app.modules.riders.deps import OptionalRiderLocationStoreDep, RedisDep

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


# --- The board's collaborators --------------------------------------------


def get_board_service(
    session: DbSession,
    admin: AdminServiceDep,
    locations: OptionalRiderLocationStoreDep,
) -> BoardService:
    """The board, tolerant of a deployment with no Redis.

    ``OptionalRiderLocationStoreDep`` rather than the required one because the
    job half of the board is perfectly good on its own — a missing Redis should
    cost the dots, not the screen.
    """
    return BoardService(session, admin, locations)


BoardServiceDep = Annotated[BoardService, Depends(get_board_service)]


def get_job_exception_service(
    session: DbSession, admin: AdminServiceDep
) -> JobExceptionService:
    return JobExceptionService(session, admin)


JobExceptionServiceDep = Annotated[
    JobExceptionService, Depends(get_job_exception_service)
]


def get_earnings_service(session: DbSession) -> EarningsService:
    return EarningsService(session)


EarningsServiceDep = Annotated[EarningsService, Depends(get_earnings_service)]


def get_member_service(
    session: DbSession, verifications: EmailVerificationServiceDep
) -> MemberService:
    return MemberService(
        FleetUserRepository(session), FleetSessionService(session), verifications
    )


MemberServiceDep = Annotated[MemberService, Depends(get_member_service)]


def get_ws_ticket_store(redis: RedisDep) -> WsTicketStore:
    return WsTicketStore(redis)


WsTicketStoreDep = Annotated[WsTicketStore, Depends(get_ws_ticket_store)]
