"""FastAPI wiring for email verification."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends

from app.core.config import Settings, get_settings
from app.core.deps import EmailSenderDep
from app.core.ratelimit import rate_limit
from app.core.security import DbSession
from app.modules.email.repository import EmailVerificationRepository
from app.modules.email.service import EmailVerificationService


def get_email_verification_service(
    session: DbSession,
    sender: EmailSenderDep,
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmailVerificationService:
    return EmailVerificationService(
        tokens=EmailVerificationRepository(session),
        sender=sender,
        settings=settings,
    )


EmailVerificationServiceDep = Annotated[
    EmailVerificationService, Depends(get_email_verification_service)
]

# Per client IP, on top of the per-account cooldown the service applies. The
# cooldown protects one inbox from a jammed button; this protects every inbox
# from one host working through a list of addresses.
email_verify_send_rate_limit = rate_limit(
    "email_verify_send", "email_verify_send_limit", "email_verify_send_window_s"
)
