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


class PaystackProvider(Protocol):
    """Initiates a Paystack transaction and reports its settlement status."""

    async def initialize_payment(
        self, *, email: str, amount: float, reference: str
    ) -> PaystackCharge:
        ...

    async def get_status(self, reference: str) -> PaystackStatus:
        ...
