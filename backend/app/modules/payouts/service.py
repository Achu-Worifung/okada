"""Rider withdrawal logic.

The available balance is derived, not stored: fare earned over DELIVERED
deliveries, minus every payout that didn't fail. A row-level lock on the rider's
row serializes concurrent withdrawal requests per rider (a no-op on SQLite in
tests, where the single connection already serializes).

Deriving it is also what makes dispute escrow cheap. A completed fare is the
rider's *provisionally*: it becomes withdrawable once it has cleared, and a
dispute freezes it until an operator says whose it is. Neither needs a ledger —
both are predicates on the same sum, so releasing a hold is the absence of a row
rather than a compensating entry.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.core.exceptions import ConflictError, NotFoundError, ProviderError
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.enums import PayoutStatus
from app.modules.payment_methods.repository import SavedPaymentMethodRepository
from app.modules.payouts.models import Payout
from app.modules.payouts.repository import PayoutRepository
from app.modules.payouts.schemas import PayoutCreate
from app.modules.riders.repository import RiderRepository, RiderShiftRepository
from app.providers.payments_paystack.base import (
    PaystackStatus,
    PaystackTransfersProvider,
)

_TRANSFER_TO_PAYOUT = {
    PaystackStatus.SUCCESSFUL: PayoutStatus.SUCCESS,
    PaystackStatus.FAILED: PayoutStatus.FAILED,
}


@dataclass(frozen=True, slots=True)
class RiderBalance:
    """A rider's money, split into buckets that add up.

    ``earned`` is everything they have made and never shrinks — a rider who
    completed the job has earned the fare, whatever happens to it afterwards.
    The delivery half of it splits three disjoint ways: withdrawable, still
    clearing, and held. Hourly shift wages are always withdrawable; they are
    paid for time on shift, not for a package, so there is nothing to dispute.
    """

    completed: int
    earned: float
    withdrawn: float
    held: float
    pending_clearance: float
    #: What the rider can withdraw right now — floored at zero.
    available: float
    #: How far past their earnings a rider has already withdrawn. Non-zero only
    #: when a dispute was upheld after they cashed out; it nets off against
    #: future fares automatically, because ``withdrawn`` stays put while
    #: ``earned`` grows.
    shortfall: float


class PayoutService:
    def __init__(
        self,
        repository: PayoutRepository,
        methods: SavedPaymentMethodRepository,
        deliveries: DeliveryRepository,
        riders: RiderRepository,
        transfers: PaystackTransfersProvider,
        shifts: RiderShiftRepository,
        settings: Settings,
    ) -> None:
        self._repository = repository
        self._methods = methods
        self._deliveries = deliveries
        self._riders = riders
        self._transfers = transfers
        self._shifts = shifts
        self._settings = settings

    def _clearing_cutoff(self) -> datetime | None:
        """The moment a delivery must have completed by to have cleared.

        None when the clearing period is switched off, which the repository
        reads as "every completed fare counts immediately"."""
        hours = self._settings.payout_clearing_hours
        if hours <= 0:
            return None
        return datetime.now(UTC) - timedelta(hours=hours)

    async def balance(self, user_id: uuid.UUID) -> RiderBalance:
        """Everything the rider has made, and how much of it they can take out.

        Earnings are delivery fares plus hourly-shift wages, so a launch rider
        paid hourly can withdraw exactly what they've clocked."""
        completed, delivery_earned = await self._deliveries.earnings_for_rider(user_id)
        hourly_earned = await self._shifts.total_earnings(user_id)
        held = await self._deliveries.held_fare_for_rider(user_id)
        withdrawable_fare = await self._deliveries.withdrawable_fare_for_rider(
            user_id, cleared_before=self._clearing_cutoff()
        )
        withdrawn = await self._repository.withdrawn_total(user_id)

        earned = round(delivery_earned + hourly_earned, 2)
        # The three fare buckets are disjoint by construction, so whatever the
        # other two don't account for is still clearing.
        pending_clearance = round(delivery_earned - held - withdrawable_fare, 2)
        net = round(withdrawable_fare + hourly_earned - withdrawn, 2)
        return RiderBalance(
            completed=completed,
            earned=earned,
            withdrawn=withdrawn,
            held=round(held, 2),
            pending_clearance=max(pending_clearance, 0.0),
            available=max(net, 0.0),
            shortfall=round(-net, 2) if net < 0 else 0.0,
        )

    async def request_payout(self, user_id: uuid.UUID, payload: PayoutCreate) -> Payout:
        # Serialize per rider: every withdrawal locks the same rider row. No
        # row means the user never rode — their balance is 0 and the amount
        # check below rejects the request without needing the lock.
        await self._riders.lock_by_user(user_id)

        method = await self._methods.get_for_user(payload.payment_method_id, user_id)
        if method is None:
            raise NotFoundError("Payment method not found.")
        if await self._repository.has_pending(user_id):
            raise ConflictError("A withdrawal is already in progress.")

        amount = round(payload.amount, 2)
        balance = await self.balance(user_id)
        if amount > balance.available:
            # Say which constraint is actually biting. "Exceeds your available
            # balance" in front of a rider looking at money they can see is how
            # a hold turns into a support ticket.
            if balance.held > 0:
                raise ConflictError(
                    f"Amount exceeds your available balance. GH₵{balance.held:.2f} "
                    "is on hold while a delivery is under review."
                )
            if balance.pending_clearance > 0:
                raise ConflictError(
                    f"Amount exceeds your available balance. "
                    f"GH₵{balance.pending_clearance:.2f} is still clearing."
                )
            raise ConflictError("Amount exceeds your available balance.")

        payout = await self._repository.add(
            Payout(user_id=user_id, payment_method_id=method.id, amount=amount)
        )
        try:
            transfer = await self._transfers.create_transfer(
                amount=amount,
                reference=str(payout.id),
                phone=method.phone,
                provider=method.provider.value,
                account_name=method.account_name,
                recipient_code=method.paystack_recipient_code,
            )
        except ProviderError:
            payout.status = PayoutStatus.FAILED
            raise
        payout.provider_ref = transfer.reference
        if transfer.recipient_code:
            method.paystack_recipient_code = transfer.recipient_code
        payout.status = _TRANSFER_TO_PAYOUT.get(transfer.status, PayoutStatus.PENDING)
        return payout

    async def list_for_user(
        self, user_id: uuid.UUID, *, limit: int, offset: int
    ) -> list[Payout]:
        return await self._repository.list_for_user(
            user_id, limit=limit, offset=offset
        )
