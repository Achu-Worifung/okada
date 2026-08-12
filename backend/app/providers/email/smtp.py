"""SMTP implementation of :class:`EmailSender`.

Uses the standard library's ``smtplib`` + ``email.message`` — no third-party
dependency — run in a worker thread so the blocking socket I/O never stalls the
event loop (the same shape the Azure/Spaces storage backends use for their sync
SDKs).
"""
from __future__ import annotations

import asyncio
import smtplib
from email.message import EmailMessage

from app.core.exceptions import ProviderError
from app.core.logging import get_logger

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
        email_from: str,
    ) -> None:
        self._host = host
        self._port = port
        self._username = username
        self._password = password
        self._use_tls = use_tls
        self._from = email_from

    async def send(
        self, *, to: str, subject: str, body: str, html: str | None = None
    ) -> None:
        message = EmailMessage()
        message["From"] = self._from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        if html is not None:
            message.add_alternative(html, subtype="html")
        await asyncio.to_thread(self._send_sync, message)

    def _send_sync(self, message: EmailMessage) -> None:
        try:
            with smtplib.SMTP(self._host, self._port, timeout=10) as smtp:
                if self._use_tls:
                    smtp.starttls()
                if self._username and self._password:
                    smtp.login(self._username, self._password)
                smtp.send_message(message)
        except (smtplib.SMTPException, OSError) as exc:
            logger.error("smtp_send_error", error=str(exc))
            raise ProviderError("Email provider request failed.") from exc
