"""Selects the Paystack provider implementation based on configuration."""
from __future__ import annotations

from app.core.config import Settings
from app.providers.payments_paystack.base import (
    PaystackProvider,
    PaystackTransfersProvider,
)
from app.providers.payments_paystack.fake import (
    FakePaystackProvider,
    FakePaystackTransfersProvider,
)
from app.providers.payments_paystack.provider import (
    PaystackTransactionsProvider,
    PaystackTransfersApiProvider,
)


def build_paystack_provider(settings: Settings) -> PaystackProvider:
    if settings.providers_live and settings.paystack_secret_key:
        return PaystackTransactionsProvider(
            secret_key=settings.paystack_secret_key,
            base_url=settings.paystack_base_url,
        )
    return FakePaystackProvider()


def build_paystack_transfers_provider(settings: Settings) -> PaystackTransfersProvider:
    if settings.providers_live and settings.paystack_secret_key:
        return PaystackTransfersApiProvider(
            secret_key=settings.paystack_secret_key,
            base_url=settings.paystack_base_url,
        )
    return FakePaystackTransfersProvider()
