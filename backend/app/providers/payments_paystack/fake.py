"""Development/test Paystack provider — instantly successful, no network."""
from __future__ import annotations

import uuid

from app.providers.payments_paystack.base import (
    PaystackCharge,
    PaystackProvider,
    PaystackStatus,
)


class FakePaystackProvider(PaystackProvider):
    async def initialize_payment(
        self, *, email: str, amount: float, reference: str
    ) -> PaystackCharge:
        ref = reference or str(uuid.uuid4())
        return PaystackCharge(reference=ref, status=PaystackStatus.SUCCESSFUL)

    async def get_status(self, reference: str) -> PaystackStatus:
        return PaystackStatus.SUCCESSFUL
