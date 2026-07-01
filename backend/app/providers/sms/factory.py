"""Selects the SMS verifier implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.sms.base import SmsVerifier
from app.providers.sms.fake import FakeSmsVerifier
from app.providers.sms.twilio import TwilioSmsVerifier


def build_sms_verifier(settings: Settings) -> SmsVerifier:
    if settings.providers_live and settings.twilio_account_sid:
        return TwilioSmsVerifier(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            verify_service_sid=settings.twilio_verify_service_sid or "",
        )
    return FakeSmsVerifier()
