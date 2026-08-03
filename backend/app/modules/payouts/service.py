"""Rider withdrawal logic.

The available balance is derived, not stored: lifetime fare earned over
DELIVERED deliveries minus every payout that didn't fail. A row-level lock on
the rider's row serializes concurrent withdrawal requests per rider (a no-op
on SQLite in tests, where the single connection already serializes).
"""
from __future__ import annotations

import uuid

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


class PayoutService:
    def __init__(
        self,
        repository: PayoutRepository,
        methods: SavedPaymentMethodRepository,
        deliveries: DeliveryRepository,
        riders: RiderRepository,
        transfers: PaystackTransfersProvider,
        shifts: RiderShiftRepository,
    ) -> None:
        self._repository = repository
        self._methods = methods
        self._deliveries = deliveries
        self._riders = riders
        self._transfers = transfers
        self._shifts = shifts

    async def balance(self, user_id: uuid.UUID) -> tuple[int, float, float, float]:
        """(completed deliveries, total earned, total withdrawn, available).

        Earnings are the sum of delivery fares and hourly-shift wages, so a
        launch rider paid hourly can withdraw exactly what they've clocked."""
        completed, delivery_earned = await self._deliveries.earnings_for_rider(user_id)
        hourly_earned = await self._shifts.total_earnings(user_id)
        earned = round(delivery_earned + hourly_earned, 2)
        withdrawn = await self._repository.withdrawn_total(user_id)
        available = round(earned - withdrawn, 2)
        return completed, earned, withdrawn, available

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
        _, _, _, available = await self.balance(user_id)
        if amount > available:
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
