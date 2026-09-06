"""Partner authentication: resolve an API key to its service-account user.

Mirrors the shape of :func:`app.core.security.get_current_user_id` but reads an
opaque API key from ``Authorization: Bearer`` instead of decoding a JWT. Applied
at the partner router level, so partner endpoints accept only API keys.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitedError, UnauthorizedError
from app.core.ratelimit import RateLimiter, RateLimitRedisDep
from app.core.security import DbSession
from app.core.tenancy import bind_tenant, bypass_tenant_scope
from app.modules.api_keys.models import ApiKey
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.api_keys.security import hash_key
from app.modules.api_keys.service import ApiKeyService
from app.modules.users.repository import UserRepository

# A distinct scheme instance so the OpenAPI docs show "partner API key" auth
# separately from the mobile bearer JWT.
_api_bearer = HTTPBearer(auto_error=False, scheme_name="PartnerApiKey")


@dataclass(slots=True)
class Partner:
    """The authenticated partner behind a request."""

    api_key: ApiKey

    @property
    def user_id(self) -> uuid.UUID:
        return self.api_key.user_id


async def get_api_partner(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_api_bearer)],
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    redis: RateLimitRedisDep,
) -> Partner:
    if credentials is None:
        raise UnauthorizedError("API key required.")
    # Read across tenants on purpose: the presented key is the only identity
    # this request has, so the row that names the fleet cannot itself be found
    # by fleet. ``api_keys`` is exempt from row-level security for exactly this
    # reason — see ``RLS_EXEMPT_TABLES``.
    with bypass_tenant_scope():
        api_key = await ApiKeyRepository(session).get_active_by_hash(
            hash_key(credentials.credentials)
        )
    if api_key is None:
        raise UnauthorizedError("Invalid or revoked API key.")
    # Everything after this line — including the route handler — is that
    # fleet's, and nothing else's.
    bind_tenant(api_key.tenant_id)

    # Per-key fixed-window limiting (fail-open when Redis is absent), so one
    # partner can't exhaust the platform. Keyed by key id, not client IP.
    limit = settings.partner_rate_limit
    if redis is not None and limit > 0:
        allowed = await RateLimiter(redis).allow(
            f"rl:t:{api_key.tenant_id}:partner:{api_key.id}",
            limit=limit,
            window_s=settings.partner_rate_window_s,
        )
        if not allowed:
            raise RateLimitedError(
                "API rate limit exceeded. Please slow down.",
                retry_after=settings.partner_rate_window_s,
            )

    # Best-effort usage stamp (committed with the request's session).
    api_key.last_used_at = datetime.now(UTC)
    return Partner(api_key=api_key)


PartnerDep = Annotated[Partner, Depends(get_api_partner)]


def get_api_key_service(session: DbSession) -> ApiKeyService:
    return ApiKeyService(ApiKeyRepository(session), UserRepository(session))


ApiKeyServiceDep = Annotated[ApiKeyService, Depends(get_api_key_service)]
