"""JWT issuing/verification and the authenticated-user dependency."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, NamedTuple

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.exceptions import UnauthorizedError
from app.core.tenancy import DEFAULT_TENANT_ID, bind_tenant

_bearer = HTTPBearer(auto_error=False)

# Audiences a token may be issued for. One secret signs both, so the claim is
# what keeps them apart: a fleet-console session must never open a rider's
# account, and a phone login must never reach the console's key management.
SCOPE_USER = "user"
# Renamed from "developer" with the pivot: the portal that mints API keys is
# now the fleet console, and the same account signs into both. Tokens issued
# under the old spelling stop working — there are no production users, and a
# dual-accept branch for a claim nobody holds is a branch nobody would ever
# remove.
SCOPE_FLEET = "fleet"


def create_access_token(
    *,
    subject: str,
    settings: Settings,
    scope: str = SCOPE_USER,
    tenant_id: uuid.UUID | None = None,
) -> str:
    """Create a signed JWT whose ``sub`` claim is the subject id.

    ``tid`` names the fleet the session belongs to. It is carried in the token
    rather than looked up from the subject because the lookup would itself be a
    tenant-scoped query — you cannot read the user row that tells you the tenant
    without already knowing the tenant. Signed, so it cannot be edited into
    another fleet's id.
    """
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, object] = {
        "sub": subject,
        "scope": scope,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    if tenant_id is not None:
        payload["tid"] = str(tenant_id)
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


class TokenClaims(NamedTuple):
    """What a verified token tells us: who, and which fleet."""

    subject: str
    tenant_id: uuid.UUID


def decode_token_claims(
    token: str, settings: Settings, *, scope: str = SCOPE_USER
) -> TokenClaims:
    """Verify a token and return its subject and tenant.

    Tokens minted before either claim existed carry no ``scope`` and no ``tid``;
    they are read as :data:`SCOPE_USER` on the founding tenant, so app sessions
    issued before the pivot keep working rather than logging every rider out on
    deploy day. That fallback is safe only while one tenant exists, and stops
    being reachable once existing tokens expire (thirty days).
    """
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:  # noqa: BLE001 - normalised to a domain error
        raise UnauthorizedError("Invalid or expired token.") from exc
    if payload.get("scope", SCOPE_USER) != scope:
        raise UnauthorizedError("This token is not valid for this API.")
    subject = payload.get("sub")
    if not subject:
        raise UnauthorizedError("Token missing subject.")
    raw_tenant = payload.get("tid")
    if raw_tenant is None:
        return TokenClaims(subject, DEFAULT_TENANT_ID)
    try:
        return TokenClaims(subject, uuid.UUID(raw_tenant))
    except (ValueError, TypeError) as exc:
        raise UnauthorizedError("Malformed token tenant.") from exc


def decode_token(token: str, settings: Settings, *, scope: str = SCOPE_USER) -> str:
    """The subject of a valid token. See :func:`decode_token_claims`."""
    return decode_token_claims(token, settings, scope=scope).subject


async def get_current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> uuid.UUID:
    """The authenticated user's id — and, as a side effect, their fleet.

    Binding the tenant here rather than in a separate dependency is deliberate:
    the two must not be able to come apart. A route that authenticates a user
    but leaves the tenant context unset would read the founding tenant's rows
    under the application filter, and zero rows under row-level security —
    neither of which is what it asked for.
    """
    if credentials is None:
        raise UnauthorizedError("Authentication required.")
    claims = decode_token_claims(credentials.credentials, settings)
    bind_tenant(claims.tenant_id)
    try:
        return uuid.UUID(claims.subject)
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject.") from exc


# Re-exported for convenience so modules import session dependency from one place.
DbSession = Annotated[AsyncSession, Depends(get_session)]
CurrentUserId = Annotated[uuid.UUID, Depends(get_current_user_id)]
