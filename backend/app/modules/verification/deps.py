"""Dependencies for the verification module: the service and the admin guard."""
from __future__ import annotations

import secrets
from typing import Annotated

from fastapi import Depends, Header

from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError
from app.core.security import DbSession
from app.core.storage import build_file_storage
from app.modules.verification.repository import RiderDocumentRepository
from app.modules.verification.service import VerificationService


def get_verification_service(
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> VerificationService:
    return VerificationService(
        RiderDocumentRepository(session),
        build_file_storage(settings),
        settings,
    )


VerificationServiceDep = Annotated[
    VerificationService, Depends(get_verification_service)
]


async def require_admin(
    settings: Annotated[Settings, Depends(get_settings)],
    x_admin_key: Annotated[str | None, Header(alias="X-Admin-Key")] = None,
) -> None:
    """Gate the admin verification endpoints behind a shared secret.

    Disabled (always 403) unless ``ADMIN_API_KEY`` is configured, so there is
    never an accidentally-open admin surface.
    """
    # Constant-time compare so a wrong key can't be recovered byte-by-byte from
    # response timing. Bail first when unconfigured (no key → surface closed).
    if not settings.admin_api_key or not secrets.compare_digest(
        x_admin_key or "", settings.admin_api_key
    ):
        raise ForbiddenError("Admin access required.")


AdminGuard = Depends(require_admin)
