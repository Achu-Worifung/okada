"""HTTP routes for the developer portal (self-serve partner onboarding).

Authenticated by a portal session JWT, *not* by an API key: these are the
endpoints a developer's browser calls to get and manage the keys that then
authenticate their server against :mod:`app.modules.api_keys.partner_router`.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.core.deps import PaginationDep
from app.core.exceptions import NotFoundError
from app.core.security import DbSession
from app.modules.api_keys.schemas import (
    ApiKeyIssuedResponse,
    ApiKeyRead,
    WebhookConfigRead,
    WebhookConfigUpdate,
)
from app.modules.deliveries.router import DeliveryServiceDep
from app.modules.deliveries.schemas import DeliveryRead
from app.modules.email.deps import email_verify_send_rate_limit
from app.modules.email.schemas import VerificationSentResponse, VerifyEmailRequest
from app.modules.fleet.deps import (
    CurrentFleetSession,
    CurrentFleetUser,
    FleetUserServiceDep,
    developer_auth_rate_limit,
)
from app.modules.fleet.schemas import (
    FleetAuthResponse,
    FleetKeyCreateRequest,
    FleetLoginRequest,
    FleetRegisterRequest,
    FleetSessionRead,
    FleetUserRead,
    PasswordResetConfirm,
    PasswordResetRequest,
    PasswordResetSentResponse,
)
from app.modules.fleet.session_service import FleetSessionService

router = APIRouter(prefix="/fleet", tags=["fleet"])


@router.post(
    "/register",
    response_model=FleetAuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(developer_auth_rate_limit)],
)
async def register(
    payload: FleetRegisterRequest, service: FleetUserServiceDep
) -> FleetAuthResponse:
    """Create a partner account and sign it straight in. No keys yet — mint the
    first one from `POST /developer/keys`."""
    return await service.register(
        email=payload.email, password=payload.password, company=payload.company
    )


@router.post(
    "/login",
    response_model=FleetAuthResponse,
    dependencies=[Depends(developer_auth_rate_limit)],
)
async def login(
    payload: FleetLoginRequest, service: FleetUserServiceDep
) -> FleetAuthResponse:
    return await service.login(
        email=payload.email, password=payload.password, fleet=payload.fleet
    )


@router.get("/me", response_model=FleetUserRead)
async def me(account: CurrentFleetUser) -> FleetUserRead:
    return FleetUserRead.model_validate(account)


@router.post(
    "/password/reset",
    response_model=PasswordResetSentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(developer_auth_rate_limit)],
)
async def request_password_reset(
    payload: PasswordResetRequest, service: FleetUserServiceDep
) -> PasswordResetSentResponse:
    """Start a password reset. Always answers the same way — see
    ``PasswordResetSentResponse``."""
    await service.request_password_reset(email=payload.email, fleet=payload.fleet)
    return PasswordResetSentResponse()


@router.post("/password/reset/confirm", response_model=FleetAuthResponse)
async def confirm_password_reset(
    payload: PasswordResetConfirm, service: FleetUserServiceDep
) -> FleetAuthResponse:
    """Spend a reset link, set a new password, and sign in.

    Session-free like ``/verify-email``: the link is opened wherever the mail
    was read, routinely not the browser that asked for it.
    """
    return await service.confirm_password_reset(
        token=payload.token, new_password=payload.new_password
    )


@router.post("/verify-email", response_model=FleetUserRead)
async def confirm_email(
    payload: VerifyEmailRequest, service: FleetUserServiceDep
) -> FleetUserRead:
    """Spend a confirmation link.

    Deliberately session-free: the link is opened wherever the mail was read,
    which is routinely not the browser that signed up.
    """
    account = await service.confirm_email(payload.token)
    return FleetUserRead.model_validate(account)


@router.post(
    "/verify-email/send",
    response_model=VerificationSentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(email_verify_send_rate_limit)],
)
async def resend_verification(
    account: CurrentFleetUser, service: FleetUserServiceDep
) -> VerificationSentResponse:
    """Send the confirmation link again, retiring any still outstanding."""
    return await service.resend_verification(account)


@router.get("/keys", response_model=list[ApiKeyRead])
async def list_keys(
    account: CurrentFleetUser,
    service: FleetUserServiceDep,
    pagination: PaginationDep,
) -> list[ApiKeyRead]:
    """This account's keys, newest first. Secrets are never included."""
    keys = await service.list_keys(
        account, limit=pagination.limit, offset=pagination.offset
    )
    return [ApiKeyRead.model_validate(k) for k in keys]


@router.post(
    "/keys", response_model=ApiKeyIssuedResponse, status_code=status.HTTP_201_CREATED
)
async def create_key(
    payload: FleetKeyCreateRequest,
    account: CurrentFleetUser,
    service: FleetUserServiceDep,
) -> ApiKeyIssuedResponse:
    """Mint a key. The raw secret is in this response and nowhere else, ever."""
    return await service.issue_key(
        account,
        label=payload.label,
        webhook_url=(str(payload.webhook_url) if payload.webhook_url else None),
    )


@router.delete("/keys/{key_id}", response_model=ApiKeyRead)
async def revoke_key(
    key_id: uuid.UUID, account: CurrentFleetUser, service: FleetUserServiceDep
) -> ApiKeyRead:
    """Revoke a key immediately (idempotent). Deliveries it booked are kept."""
    key = await service.revoke_key(account, key_id)
    return ApiKeyRead.model_validate(key)


@router.put("/keys/{key_id}/webhook", response_model=WebhookConfigRead)
async def set_key_webhook(
    key_id: uuid.UUID,
    payload: WebhookConfigUpdate,
    account: CurrentFleetUser,
    service: FleetUserServiceDep,
) -> WebhookConfigRead:
    """Point (or clear) a key's status-callback URL. Setting one rotates the
    signing secret and returns it — capture it, it is not shown again."""
    url = str(payload.webhook_url) if payload.webhook_url is not None else None
    _, secret = await service.set_webhook(account, key_id, url)
    return WebhookConfigRead(webhook_url=url, webhook_secret=secret)


@router.get("/deliveries", response_model=list[DeliveryRead])
async def list_deliveries(
    account: CurrentFleetUser,
    deliveries: DeliveryServiceDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    """Everything booked on this account, across all of its keys — the same
    records the Partner API returns, for the portal's activity view."""
    booked = await deliveries.list_for_sender(
        account.user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DeliveryRead.model_validate(d) for d in booked]


# --- Ending a session ------------------------------------------------------


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(record: CurrentFleetSession, session: DbSession) -> None:
    """End the session behind this request.

    Slice 5 made sessions rows precisely so they could be ended, then never
    exposed the door. Without this, signing out could only ever clear a cookie
    while leaving the token live — the *appearance* of signing out, which is
    worse than not offering it, because someone who thinks they signed out on a
    shared machine stops worrying about it.

    Idempotent: revoking an already-revoked session is a no-op, so a double
    click on Sign out is not an error.
    """
    await FleetSessionService(session).revoke(record)


@router.get("/sessions", response_model=list[FleetSessionRead])
async def list_sessions(
    record: CurrentFleetSession, session: DbSession
) -> list[FleetSessionRead]:
    """Every browser currently signed in as this person.

    The Team page reads this so an owner can answer "where am I signed in?" and
    end anything they do not recognise — the laptop left in a taxi, the machine
    at an internet café.
    """
    rows = await FleetSessionService(session).list_for_user(record.fleet_user_id)
    return [
        FleetSessionRead(
            **{
                f: getattr(row, f)
                for f in (
                    "id",
                    "token_prefix",
                    "created_at",
                    "last_seen_at",
                    "expires_at",
                    "user_agent",
                )
            },
            current=row.id == record.id,
        )
        for row in rows
    ]


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: uuid.UUID, record: CurrentFleetSession, session: DbSession
) -> None:
    """End one of *your own* sessions.

    Scoped to the caller's own rows rather than the fleet's: ending a
    colleague's session is a different act with different consequences, and it
    belongs to the owner-only member management in the console, not here. A
    session id that is not yours is not found rather than forbidden — knowing
    that an id exists is already more than a caller needs.
    """
    service = FleetSessionService(session)
    target = next(
        (
            row
            for row in await service.list_for_user(record.fleet_user_id)
            if row.id == session_id
        ),
        None,
    )
    if target is None:
        raise NotFoundError("Session not found.")
    await service.revoke(target)
