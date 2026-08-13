"""Selects the email sender implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.email.base import EmailSender
from app.providers.email.fake import FakeEmailSender
from app.providers.email.resend import ResendEmailSender
from app.providers.email.smtp import SmtpEmailSender


def build_email_sender(settings: Settings) -> EmailSender:
    """Resend, else SMTP, else the recording fake — and only when mail is live.

    The ``email_provider_live`` gate is half of every branch on purpose. A key
    or an SMTP host alone shouldn't start mailing real addresses from a laptop,
    and ``EMAILS_LIVE`` with neither configured would fail on the first signup
    rather than at boot.

    Resend wins when both are configured: it is the one that carries the HTML
    part reliably, and the verification link is the mail that matters most.
    """
    if settings.email_provider_live:
        if settings.resend_api_key:
            return ResendEmailSender(
                api_key=settings.resend_api_key,
                from_address=settings.email_from,
                reply_to=settings.email_reply_to,
            )
        if settings.smtp_host:
            return SmtpEmailSender(
                host=settings.smtp_host,
                port=settings.smtp_port,
                username=settings.smtp_username,
                password=settings.smtp_password,
                use_tls=settings.smtp_use_tls,
                from_address=settings.email_from,
                reply_to=settings.email_reply_to,
            )
    return FakeEmailSender()
