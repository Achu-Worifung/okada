"""SMTP implementation of :class:`EmailSender`.

Uses the standard library's ``smtplib`` + ``email.message`` — no third-party
dependency — run in a worker thread so the blocking socket I/O never stalls the
event loop (the same shape the Azure/Spaces storage backends use for their sync
SDKs).
"""
from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage as MimeMessage

from app.core.exceptions import ProviderError
from app.core.logging import get_logger
from app.providers.email.base import EmailMessage

logger = get_logger(__name__)


class SmtpEmailSender:
    def __init__(
        self,
        *,
        host: str,
        port: int,
        username: str | None,
        password: str | None,
        use_tls: bool,
        from_address: str,
        reply_to: str | None = None,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._from = from_address
        self._reply_to = reply_to

    async def send(self, message: EmailMessage) -> None:
        mime = MimeMessage()
        mime["From"] = self._from
        mime["To"] = message.to
        mime["Subject"] = message.subject
        if self._reply_to:
            mime["Reply-To"] = self._reply_to
        # Plain text first, then HTML as the alternative: ``add_alternative``
        # appends, and a multipart/alternative is read bottom-up by clients, so
        # this order is what makes the HTML part the one that gets shown.
        mime.set_content(message.text)
        mime.add_alternative(message.html, subtype="html")
        await asyncio.to_thread(self._send_sync, mime)

    def _send_sync(self, mime: MimeMessage) -> None:
        try:
            with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
                if self._use_tls:
                    smtp.starttls()
                if self._username and self._password:
                    smtp.login(self._username, self._password)
                smtp.send_message(mime)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("smtp_send_error", error=str(exc))
            raise ProviderError("Email provider request failed.") from exc
