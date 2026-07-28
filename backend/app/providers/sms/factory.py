"""Selects the SMS verifier implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.sms.base import SmsSender, SmsVerifier
from app.providers.sms.fake import FakeSmsSender, FakeSmsVerifier
from app.providers.sms.twilio import TwilioSmsSender, TwilioSmsVerifier


def build_sms_verifier(settings: Settings) -> SmsVerifier:
    if settings.providers_live and settings.twilio_account_sid:
        return TwilioSmsVerifier(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            verify_service_sid=settings.twilio_verify_service_sid or "",
        )
    return FakeSmsVerifier()


def build_sms_sender(settings: Settings) -> SmsSender:
    if settings.providers_live and settings.twilio_account_sid and settings.twilio_from_number:
        return TwilioSmsSender(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            from_number=settings.twilio_from_number,
        )
    return FakeSmsSender()
