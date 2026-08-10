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
        delivery_id: uuid.UUID | None = None,
        order_id: uuid.UUID | None = None,
        method: PaymentMethod,
        amount: float,
        payer_email: str,
        momo: SavedPaymentMethod | None = None,
    ) -> Payment:
        """Create a payment record, initiating a Paystack transaction when applicable.

        Charges a delivery (courier flow) or an order (shop flow) — pass exactly
        one id. With a saved MoMo account the wallet is debited directly;
        otherwise the hosted-checkout transaction is initialized. Either way the
        reference is that id, so the webhook reconciles them the same way.
        """
        reference = delivery_id or order_id
        if reference is None:
            raise ValueError("charge() needs a delivery_id or an order_id.")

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
            order_id=order_id,
            method=method,
            amount=amount,
            status=status,
            provider_ref=provider_ref,
        )
        return await self._repository.add(payment)
