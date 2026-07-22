"""Paystack payment collection provider interface."""
from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class PaystackStatus(StrEnum):
    PENDING = "pending"
    SUCCESSFUL = "successful"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PaystackCharge:
    reference: str
    status: PaystackStatus
    # Hosted checkout URL the customer completes payment on (None once settled).
    authorization_url: str | None = None


@dataclass(frozen=True, slots=True)
class PaystackTransfer:
    reference: str
    status: PaystackStatus
    # Reusable transfer-recipient code — cache it so the recipient is created once.
    recipient_code: str | None = None
    transfer_code: str | None = None


class PaystackProvider(Protocol):
    """Initiates a Paystack transaction and reports its settlement status."""

    async def initialize_payment(
        self, *, email: str, amount: float, reference: str
    ) -> PaystackCharge:
        ...

    async def charge_momo(
        self, *, email: str, amount: float, reference: str, phone: str, provider: str
    ) -> PaystackCharge:
        """Debit a Mobile Money wallet directly (no hosted checkout).

        ``provider`` is a :class:`app.modules.enums.MomoProvider` value.
        """
        ...

    async def get_status(self, reference: str) -> PaystackStatus:
        ...


class PaystackTransfersProvider(Protocol):
    """Sends money out (rider payouts) via Paystack Transfers."""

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
        ...
