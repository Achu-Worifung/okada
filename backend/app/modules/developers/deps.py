"""Developer-portal authentication: resolve a session JWT to its account.

Separate from :func:`app.core.security.get_current_user_id` by the token's
``scope`` claim — a sender's app session cannot manage API keys, and a portal
session cannot book deliveries as a person.
"""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import UnauthorizedError
from app.core.ratelimit import rate_limit
from app.core.security import SCOPE_DEVELOPER, DbSession, decode_token_claims
from app.core.tenancy import bind_tenant
from app.modules.api_keys.deps import get_api_key_service
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.service import ApiKeyService
from app.modules.developers.models import DeveloperAccount
from app.modules.developers.repository import DeveloperAccountRepository
from app.modules.developers.service import DeveloperService
from app.modules.email.deps import EmailVerificationServiceDep

# A distinct scheme so the OpenAPI docs list the portal session separately from
# both the mobile JWT and the partner API key.
_bearer = HTTPBearer(auto_error=False, scheme_name="DeveloperSession")


def get_developer_service(
    session: DbSession,
    api_keys: Annotated[ApiKeyService, Depends(get_api_key_service)],
    verifications: EmailVerificationServiceDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeveloperService:
    return DeveloperService(
        accounts=DeveloperAccountRepository(session),
        keys=ApiKeyRepository(session),
        api_keys=api_keys,
        verifications=verifications,
        settings=settings,
    )


DeveloperServiceDep = Annotated[DeveloperService, Depends(get_developer_service)]


async def get_current_developer(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeveloperAccount:
    if credentials is None:
        raise UnauthorizedError("Sign in to manage your API keys.")
    claims = decode_token_claims(
        credentials.credentials, settings, scope=SCOPE_DEVELOPER
    )
    # Before the account is loaded, not after: the load is itself a
    # tenant-scoped read, so the tenant has to be bound first.
    bind_tenant(claims.tenant_id)
    try:
        account_id = uuid.UUID(claims.subject)
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject.") from exc

    account = await DeveloperAccountRepository(session).get(account_id)
    if account is None:
        # The account was deleted while a session was still live.
        raise UnauthorizedError("This account no longer exists.")
    return account


CurrentDeveloper = Annotated[DeveloperAccount, Depends(get_current_developer)]

# Brute-force protection on the credential endpoints, per client IP. Fail-open
# without Redis, like every other limiter here.
developer_auth_rate_limit = rate_limit(
    "developer_auth", "developer_auth_limit", "developer_auth_window_s"
)
