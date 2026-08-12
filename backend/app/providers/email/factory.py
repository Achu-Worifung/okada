"""Selects the email sender implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.email.base import EmailSender
from app.providers.email.fake import FakeEmailSender
from app.providers.email.smtp import SmtpEmailSender


def build_email_sender(settings: Settings) -> EmailSender:
    if settings.providers_live and settings.smtp_host:
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_username,
            password=settings.smtp_password,
            use_tls=settings.smtp_use_tls,
            email_from=settings.email_from,
        )
    return FakeEmailSender()
