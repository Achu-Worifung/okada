"""Selects the email sender implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.email.base import EmailSender
from app.providers.email.fake import FakeEmailSender
from app.providers.email.resend import ResendEmailSender


def build_email_sender(settings: Settings) -> EmailSender:
    """Resend when it is live *and* keyed; the recording fake otherwise.

    Both halves matter. ``EMAILS_LIVE`` without a key would fail on the first
    signup rather than at boot, and a key alone shouldn't start mailing real
    addresses from a laptop.
    """
    if settings.email_provider_live and settings.resend_api_key:
        return ResendEmailSender(
            api_key=settings.resend_api_key,
            from_address=settings.email_from,
            reply_to=settings.email_reply_to,
        )
    return FakeEmailSender()
