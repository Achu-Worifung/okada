"""Development/test email sender — delivers nothing, remembers everything.

The kept messages are what makes the verification flow exercisable offline: a
test (and a developer running the stack with no Resend key) reads the link out
of :data:`OUTBOX` instead of out of an inbox. Nothing outside dev and the test
suite may import it — the real sender has no outbox, by design.
"""
from __future__ import annotations

from app.core.logging import get_logger
from app.providers.email.base import EmailMessage

logger = get_logger(__name__)

#: Every message this process "sent", oldest first. Cleared per test by the
#: suite's autouse fixture; unbounded in dev, which is fine for a dev process.
OUTBOX: list[EmailMessage] = []


class FakeEmailSender:
    async def send(self, message: EmailMessage) -> None:
        OUTBOX.append(message)
        # The plain-text part carries the verification URL in a readable form,
        # so a developer with no mail server can copy it straight out of the log.
        logger.info(
            "fake_email_send",
            to=message.to,
            subject=message.subject,
            text=message.text,
        )


def clear_outbox() -> None:
    OUTBOX.clear()
