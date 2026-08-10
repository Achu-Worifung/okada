"""Paystack settlement webhook.

Mobile-Money / card payments settle asynchronously: ``POST /deliveries`` only
*initiates* the charge (status ``pending``), and Paystack confirms the outcome
later by calling this endpoint. Here we verify the signature, then reconcile the
delivery's payment status to what actually happened.

Security: Paystack signs the raw request body with HMAC-SHA512 using the account
secret key, in the ``x-paystack-signature`` header. We recompute it over the
exact bytes and constant-time compare; without a configured secret we can't
verify anything, so the endpoint refuses to act.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.core.security import DbSession
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.enums import PaymentStatus, PayoutStatus
from app.modules.payments.repository import PaymentRepository
from app.modules.payouts.repository import PayoutRepository

logger = get_logger(__name__)

router = APIRouter(prefix="/webhooks", tags=["payments"])

# Paystack ``data.status`` string → our settled PaymentStatus. Unknown / in-flight
# values leave the payment pending (a later event will resolve it).
_STATUS_TO_PAYMENT: dict[str, PaymentStatus] = {
    "success": PaymentStatus.PAID,
    "failed": PaymentStatus.FAILED,
    "abandoned": PaymentStatus.FAILED,
    # A reversal is money that settled and then went back — an upheld dispute,
    # or an operator refunding by hand in the Paystack dashboard. It used to be
    # recorded as FAILED, which says the charge never worked: indistinguishable
    # on a balance sheet from a card that was declined, and the opposite of the
    # truth in a support conversation.
    "reversed": PaymentStatus.REFUNDED,
    "refunded": PaymentStatus.REFUNDED,
}

# Paystack ``data.status`` for transfer.* events → our settled PayoutStatus.
_STATUS_TO_PAYOUT: dict[str, PayoutStatus] = {
    "success": PayoutStatus.SUCCESS,
    "failed": PayoutStatus.FAILED,
    "reversed": PayoutStatus.FAILED,
}


def _verify(secret: str, raw_body: bytes, signature: str) -> bool:
    expected = hmac.new(secret.encode(), raw_body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature)


@router.post("/paystack")
async def paystack_webhook(
    request: Request,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
    x_paystack_signature: Annotated[str | None, Header()] = None,
) -> dict[str, str]:
    secret = settings.paystack_secret_key
    if not secret:
        # Nothing to verify against — refuse rather than trust an unsigned call.
        raise HTTPException(status_code=503, detail="Payments webhook not configured.")

    raw = await request.body()
    if not x_paystack_signature or not _verify(secret, raw, x_paystack_signature):
        raise HTTPException(status_code=401, detail="Invalid signature.")

    try:
        payload = json.loads(raw or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Malformed payload.") from None

    data = payload.get("data") or {}
    reference = data.get("reference")

    # Charge and transfer references are both UUIDs (delivery id vs payout id),
    # so the event name is the only safe way to tell the two flows apart.
    event = str(payload.get("event") or "")
    if event.startswith("transfer."):
        payout_status = _STATUS_TO_PAYOUT.get(str(data.get("status")))
        if not reference or payout_status is None:
            return {"status": "ignored"}
        payout = await PayoutRepository(session).get_by_reference(str(reference))
        if payout is None:
            return {"status": "ignored"}
        payout.status = payout_status
        logger.info(
            "paystack_webhook_payout_reconciled",
            reference=reference,
            status=payout_status.value,
        )
        return {"status": "ok"}

    new_status = _STATUS_TO_PAYMENT.get(str(data.get("status")))
    # Only act on a reference we can resolve and a status we recognise as terminal.
    if not reference or new_status is None:
        return {"status": "ignored"}

    payments = await PaymentRepository(session).list_by_reference(reference)
    for payment in payments:
        payment.status = new_status

    # The reference is the delivery id — keep the delivery's own copy in step.
    try:
        delivery_id = uuid.UUID(str(reference))
    except ValueError:
        delivery_id = None
    if delivery_id is not None:
        delivery = await DeliveryRepository(session).get(delivery_id)
        if delivery is not None:
            delivery.payment_status = new_status

    logger.info(
        "paystack_webhook_reconciled",
        reference=reference,
        status=new_status.value,
        payments=len(payments),
    )
    return {"status": "ok"}
