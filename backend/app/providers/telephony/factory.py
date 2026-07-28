"""Selects the masked-calling provider implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.telephony.base import CallProvider
from app.providers.telephony.fake import FakeCallProvider
from app.providers.telephony.twilio import TwilioProxyProvider


def build_call_provider(settings: Settings) -> CallProvider:
    # Same gate as every other provider factory: PROVIDERS_LIVE=false (or a
    # missing Proxy service) keeps dev and the test suite fully offline on the
    # fake provider, which still exercises the whole call flow.
    if (
        settings.providers_live
        and settings.twilio_account_sid
        and settings.twilio_proxy_service_sid
    ):
        return TwilioProxyProvider(
            account_sid=settings.twilio_account_sid,
            auth_token=settings.twilio_auth_token or "",
            proxy_service_sid=settings.twilio_proxy_service_sid,
        )
    return FakeCallProvider()
