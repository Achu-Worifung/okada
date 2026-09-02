"""Payment business logic.

Cash payments are recorded as pending (settled in person on delivery). Card /
mobile-money payments are initiated through the :class:`PaystackProvider`
interface. The resulting :class:`PaymentStatus` is what the delivery should adopt.
"""
from __future__ import annotations

import uuid

from app.modules.enums import PaymentMethod, PaymentStatus
from app.modules.payment_methods.models import SavedPaymentMethod
from app.modules.payments.models import Payment
from app.modules.payments.repository import PaymentRepository
from app.providers.payments_paystack.base import PaystackProvider, PaystackStatus

_PAYSTACK_TO_PAYMENT = {
    PaystackStatus.SUCCESSFUL: PaymentStatus.PAID,
    PaystackStatus.PENDING: PaymentStatus.PENDING,
    PaystackStatus.FAILED: PaymentStatus.FAILED,
}


class PaymentService:
    def __init__(
        self, *, repository: PaymentRepository, paystack: PaystackProvider
    ) -> None:
        self._repository = repository
        self._paystack = paystack

    async def charge(
        self,
        *,
        delivery_id: uuid.UUID,
        method: PaymentMethod,
        amount: float,
        payer_email: str,
        momo: SavedPaymentMethod | None = None,
    ) -> Payment:
        """Create a payment record, initiating a Paystack transaction when applicable.

        Only reachable when ``FEATURE_PLATFORM_PAYMENTS`` is on, which it is not
        by default: taking custody of a delivery fare is the exposure the pivot
        removes. A cash delivery never comes through here — it is recorded as a
        bookkeeping fact and no money moves.
        """
        reference = delivery_id

        status = PaymentStatus.PENDING
        provider_ref: str | None = None

        if method is PaymentMethod.PAYSTACK:
            if momo is not None:
                charge = await self._paystack.charge_momo(
                    email=payer_email,
                    amount=amount,
                    reference=str(reference),
                    phone=momo.phone,
                    provider=momo.provider.value,
                )
            else:
                charge = await self._paystack.initialize_payment(
                    email=payer_email, amount=amount, reference=str(reference)
                )
            provider_ref = charge.reference
            status = _PAYSTACK_TO_PAYMENT.get(charge.status, PaymentStatus.PENDING)

        payment = Payment(
            delivery_id=delivery_id,
            method=method,
            amount=amount,
            status=status,
            provider_ref=provider_ref,
        )
        return await self._repository.add(payment)
