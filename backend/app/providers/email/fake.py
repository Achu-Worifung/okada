"""Development/test email sender — logs the message, sends nothing."""
from __future__ import annotations

from app.core.logging import get_logger

logger = get_logger(__name__)


class FakeEmailSender:
    """No-network sender. Logs the mail so dev can read what would have gone out."""

    async def send(
        self, *, to: str, subject: str, body: str, html: str | None = None
    ) -> None:
        logger.info("fake_email_message", to=to, subject=subject, body=body)
