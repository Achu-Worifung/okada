"""Development/test Paystack provider — instantly successful, no network."""
from __future__ import annotations

import uuid

from app.providers.payments_paystack.base import (
    PaystackCharge,
    PaystackProvider,
    PaystackStatus,
    PaystackTransfer,
    PaystackTransfersProvider,
)


class FakePaystackProvider(PaystackProvider):
    async def initialize_payment(
        self, *, email: str, amount: float, reference: str
    ) -> PaystackCharge:
        ref = reference or str(uuid.uuid4())
        return PaystackCharge(reference=ref, status=PaystackStatus.SUCCESSFUL)

    async def charge_momo(
        self, *, email: str, amount: float, reference: str, phone: str, provider: str
    ) -> PaystackCharge:
        ref = reference or str(uuid.uuid4())
        return PaystackCharge(reference=ref, status=PaystackStatus.SUCCESSFUL)

    async def get_status(self, reference: str) -> PaystackStatus:
        return PaystackStatus.SUCCESSFUL


class FakePaystackTransfersProvider(PaystackTransfersProvider):
    async def create_transfer(
        self,
        *,
        amount: float,
        reference: str,
        phone: str,
        provider: str,
        account_name: str,
        recipient_code: str | None,
    ) -> PaystackTransfer:
        return PaystackTransfer(
            reference=reference,
            status=PaystackStatus.SUCCESSFUL,
            recipient_code=recipient_code or "RCP_fake",
        )
