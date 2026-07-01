"""JWT issuing/verification and the authenticated-user dependency."""
from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_session
from app.core.exceptions import UnauthorizedError

_bearer = HTTPBearer(auto_error=False)


def create_access_token(*, subject: str, settings: Settings) -> str:
    """Create a signed JWT whose ``sub`` claim is the user id."""
    now = datetime.now(UTC)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": subject, "iat": int(now.timestamp()), "exp": int(expire.timestamp())}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str, settings: Settings) -> str:
    """Return the ``sub`` (user id) from a valid token, else raise."""
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError as exc:  # noqa: BLE001 - normalised to a domain error
        raise UnauthorizedError("Invalid or expired token.") from exc
    subject = payload.get("sub")
    if not subject:
        raise UnauthorizedError("Token missing subject.")
    return subject


async def get_current_user_id(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> uuid.UUID:
    """FastAPI dependency returning the authenticated user's id."""
    if credentials is None:
        raise UnauthorizedError("Authentication required.")
    subject = decode_token(credentials.credentials, settings)
    try:
        return uuid.UUID(subject)
    except ValueError as exc:
        raise UnauthorizedError("Malformed token subject.") from exc


# Re-exported for convenience so modules import session dependency from one place.
DbSession = Annotated[AsyncSession, Depends(get_session)]
CurrentUserId = Annotated[uuid.UUID, Depends(get_current_user_id)]
