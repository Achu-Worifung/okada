"""HTTP routes for the developer portal (self-serve partner onboarding).

Authenticated by a portal session JWT, *not* by an API key: these are the
endpoints a developer's browser calls to get and manage the keys that then
authenticate their server against :mod:`app.modules.api_keys.partner_router`.
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.core.deps import PaginationDep
from app.modules.api_keys.schemas import (
    ApiKeyIssuedResponse,
    ApiKeyRead,
    WebhookConfigRead,
    WebhookConfigUpdate,
)
from app.modules.deliveries.router import DeliveryServiceDep
from app.modules.deliveries.schemas import DeliveryRead
from app.modules.developers.deps import (
    CurrentDeveloper,
    DeveloperServiceDep,
    developer_auth_rate_limit,
)
from app.modules.developers.schemas import (
    DeveloperAuthResponse,
    DeveloperKeyCreateRequest,
    DeveloperLoginRequest,
    DeveloperRead,
    DeveloperRegisterRequest,
)
from app.modules.email.deps import email_verify_send_rate_limit
from app.modules.email.schemas import VerificationSentResponse, VerifyEmailRequest

router = APIRouter(prefix="/developer", tags=["developer"])


@router.post(
    "/register",
    response_model=DeveloperAuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(developer_auth_rate_limit)],
)
async def register(
    payload: DeveloperRegisterRequest, service: DeveloperServiceDep
) -> DeveloperAuthResponse:
    """Create a partner account and sign it straight in. No keys yet — mint the
    first one from `POST /developer/keys`."""
    return await service.register(
        email=payload.email, password=payload.password, company=payload.company
    )


@router.post(
    "/login",
    response_model=DeveloperAuthResponse,
    dependencies=[Depends(developer_auth_rate_limit)],
)
async def login(
    payload: DeveloperLoginRequest, service: DeveloperServiceDep
) -> DeveloperAuthResponse:
    return await service.login(email=payload.email, password=payload.password)


@router.get("/me", response_model=DeveloperRead)
async def me(account: CurrentDeveloper) -> DeveloperRead:
    return DeveloperRead.model_validate(account)


@router.post("/verify-email", response_model=DeveloperRead)
async def confirm_email(
    payload: VerifyEmailRequest, service: DeveloperServiceDep
) -> DeveloperRead:
    """Spend a confirmation link.

    Deliberately session-free: the link is opened wherever the mail was read,
    which is routinely not the browser that signed up.
    """
    account = await service.confirm_email(payload.token)
    return DeveloperRead.model_validate(account)


@router.post(
    "/verify-email/send",
    response_model=VerificationSentResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(email_verify_send_rate_limit)],
)
async def resend_verification(
    account: CurrentDeveloper, service: DeveloperServiceDep
) -> VerificationSentResponse:
    """Send the confirmation link again, retiring any still outstanding."""
    return await service.resend_verification(account)


@router.get("/keys", response_model=list[ApiKeyRead])
async def list_keys(
    account: CurrentDeveloper,
    service: DeveloperServiceDep,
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
    payload: DeveloperKeyCreateRequest,
    account: CurrentDeveloper,
    service: DeveloperServiceDep,
) -> ApiKeyIssuedResponse:
    """Mint a key. The raw secret is in this response and nowhere else, ever."""
    return await service.issue_key(
        account,
        label=payload.label,
        webhook_url=(str(payload.webhook_url) if payload.webhook_url else None),
    )


@router.delete("/keys/{key_id}", response_model=ApiKeyRead)
async def revoke_key(
    key_id: uuid.UUID, account: CurrentDeveloper, service: DeveloperServiceDep
) -> ApiKeyRead:
    """Revoke a key immediately (idempotent). Deliveries it booked are kept."""
    key = await service.revoke_key(account, key_id)
    return ApiKeyRead.model_validate(key)


@router.put("/keys/{key_id}/webhook", response_model=WebhookConfigRead)
async def set_key_webhook(
    key_id: uuid.UUID,
    payload: WebhookConfigUpdate,
    account: CurrentDeveloper,
    service: DeveloperServiceDep,
) -> WebhookConfigRead:
    """Point (or clear) a key's status-callback URL. Setting one rotates the
    signing secret and returns it — capture it, it is not shown again."""
    url = str(payload.webhook_url) if payload.webhook_url is not None else None
    _, secret = await service.set_webhook(account, key_id, url)
    return WebhookConfigRead(webhook_url=url, webhook_secret=secret)


@router.get("/deliveries", response_model=list[DeliveryRead])
async def list_deliveries(
    account: CurrentDeveloper,
    deliveries: DeliveryServiceDep,
    pagination: PaginationDep,
) -> list[DeliveryRead]:
    """Everything booked on this account, across all of its keys — the same
    records the Partner API returns, for the portal's activity view."""
    booked = await deliveries.list_for_sender(
        account.user_id, limit=pagination.limit, offset=pagination.offset
    )
    return [DeliveryRead.model_validate(d) for d in booked]
