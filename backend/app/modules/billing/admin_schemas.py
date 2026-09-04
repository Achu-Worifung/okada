"""What our own operators send when money lands.

Separate from ``schemas.py`` because everything there is what a *fleet* reads,
and this is the one thing only we write. Keeping the two apart is what stops a
customer-facing response model growing a field only an operator should see.
"""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.modules.enums import PaymentRail


class RecordPaymentRequest(BaseModel):
    """A transfer that arrived, as an operator sees it on a bank statement."""

    amount_minor: int = Field(gt=0)
    rail: PaymentRail = PaymentRail.BANK_TRANSFER
    #: The customer's transfer reference, so this row can be matched back to the
    #: statement by a human later — which is exactly how it will be matched.
    reference: str | None = Field(default=None, max_length=120)

    #: Tax the customer withheld and remitted to the GRA on our behalf.
    wht_amount_minor: int = Field(default=0, ge=0)
    #: The certificate proving they did. **Without it the withheld amount is not
    #: settled** — it is simply money we have not received — so this field is
    #: the difference between an invoice closing and staying part-paid, and it
    #: should never be filled in on the strength of a phone call.
    wht_certificate_ref: str | None = Field(default=None, max_length=120)
