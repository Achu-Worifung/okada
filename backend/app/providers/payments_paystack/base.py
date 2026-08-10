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
class ResolvedMomoAccount:
    """A Mobile Money number confirmed to exist, with the name the network holds.

    That name is authoritative and worth keeping: a debit is declined when the
    name on the account doesn't match, and the holder is a better source for it
    than whoever filled in the form.
    """

    account_name: str


@dataclass(frozen=True, slots=True)
class PaystackRefund:
    """A refund Paystack has accepted against an earlier transaction.

    ``status`` is Paystack's own — a refund is usually queued rather than
    settled on the spot, so PENDING here means accepted and in flight, not
    failed. The ``transaction.refunded`` webhook is what settles it.
    """

    reference: str
    status: PaystackStatus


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

    async def resolve_momo_account(
        self, *, phone: str, provider: str
    ) -> ResolvedMomoAccount | None:
        """Check a Mobile Money number exists on ``provider`` before it is saved.

        Returns the account when the network knows it, ``None`` when the network
        says it does not — a typo, or a number on a different network.

        Raises :class:`ProviderError` when we could not get an answer at all.
        The distinction matters to callers: "this account is bad" is grounds for
        refusing to save it, while "we couldn't reach Paystack" is not.
        """
        ...

    async def refund(self, *, reference: str, amount: float) -> PaystackRefund:
        """Return ``amount`` of the transaction at ``reference`` to the payer.

        Raises :class:`ProviderError` if Paystack refuses or can't be reached —
        a dispute resolution that meant to refund must not report success when
        no money moved.
        """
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
