"""Development/test Paystack provider — instantly successful, no network."""
from __future__ import annotations

import uuid

from app.providers.payments_paystack.base import (
    PaystackCharge,
    PaystackProvider,
    PaystackRefund,
    PaystackStatus,
    PaystackTransfer,
    PaystackTransfersProvider,
    ResolvedMomoAccount,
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

    async def resolve_momo_account(
        self, *, phone: str, provider: str
    ) -> ResolvedMomoAccount | None:
        """Every number resolves, and the holder is whatever was asked about.

        Rejection is the interesting path, but faking a real network's opinion of
        which numbers exist would be inventing an answer. Tests that need a
        refusal patch this method; everything else gets a wallet that works,
        which is what a development environment should hand you.
        """
        return ResolvedMomoAccount(account_name="")

    async def refund(self, *, reference: str, amount: float) -> PaystackRefund:
        """Every refund is accepted. Tests that need a refusal patch this."""
        return PaystackRefund(reference=reference, status=PaystackStatus.SUCCESSFUL)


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
