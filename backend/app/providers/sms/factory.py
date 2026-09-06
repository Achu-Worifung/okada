"""Selects the SMS implementation based on configuration.

The default is **Arkesel**, and that choice is the substance of risk C1 rather
than a preference. Twilio bills roughly $0.147 to text a Ghanaian number;
Arkesel bills about $0.002 for the same message to the same handset. Two texts
per delivery against $0.05–0.15 of revenue is the difference between a business
and a subsidy.

Twilio is kept, not deleted: it reaches numbers outside the aggregator's
coverage and stands in when Arkesel is down. It is simply no longer what
happens by accident.
"""
from __future__ import annotations

from app.core.config import Settings
from app.core.logging import get_logger
from app.core.redis import get_redis, redis_enabled
from app.providers.sms.arkesel import ArkeselSmsSender, ArkeselSmsVerifier
from app.providers.sms.base import SmsSender, SmsVerifier
from app.providers.sms.fake import FakeSmsSender, FakeSmsVerifier
from app.providers.sms.otp_store import OtpCodeStore
from app.providers.sms.twilio import TwilioSmsSender, TwilioSmsVerifier

logger = get_logger(__name__)


def _sender_id(settings: Settings) -> str:
    """The name a recipient sees the text from.

    A fleet's own approved ID once the networks clear it (~4 weeks, risk C3);
    ours until then, so nobody waits a month to be able to send anything.
    """
    return settings.arkesel_sender_id


def build_sms_verifier(settings: Settings) -> SmsVerifier:
    if not settings.providers_live:
        return FakeSmsVerifier()

    if settings.sms_provider == "arkesel" and settings.arkesel_api_key:
        # The aggregator is a plain pipe with no notion of a verification code,
        # so this path mints and stores its own — which needs Redis. Without it
        # there is nowhere to keep a code for five minutes, and quietly falling
        # back to the dev code would mean any six zeroes logs anybody in.
        if not redis_enabled():
            raise RuntimeError(
                "The Arkesel verifier needs REDIS_URL: it stores its own login "
                "codes, unlike Twilio Verify."
            )
        return ArkeselSmsVerifier(
            settings.arkesel_api_key,
            _sender_id(settings),
            code_store=OtpCodeStore(get_redis()),
        )

    if settings.twilio_account_sid:
        return TwilioSmsVerifier(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            verify_service_sid=settings.twilio_verify_service_sid or "",
        )
    return FakeSmsVerifier()


def build_sms_sender(settings: Settings) -> SmsSender:
    if not settings.providers_live:
        return FakeSmsSender()

    if settings.sms_provider == "arkesel" and settings.arkesel_api_key:
        return ArkeselSmsSender(settings.arkesel_api_key, _sender_id(settings))

    if settings.twilio_account_sid and settings.twilio_from_number:
        # Reachable on purpose (sms_provider="twilio", or an unkeyed
        # aggregator), and worth a line in the log either way: Twilio to Ghana
        # is ~65× the cost, so a deployment that lands here by accident should
        # leave evidence rather than a quiet invoice.
        logger.info("sms_provider_selected", provider="twilio")
        return TwilioSmsSender(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            from_number=settings.twilio_from_number,
        )
    return FakeSmsSender()
