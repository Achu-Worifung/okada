"""Invoices, and the money that settles them.

Two tables, deliberately separate, and the separation *is* the answer to risk
B1. One records **what is owed**; the other records **how it arrived**. Ghanaian
banks disable international online card payments by default and the setting
resets, so a schema that assumes a card — or any PSP at all — is a schema that
cannot be paid. Here the rail is a column, bank transfer is the default, and
moving to a reseller or a local merchant account later is a new enum member and
an adapter rather than a refactor.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.core.tenancy import TenantScoped
from app.modules.enums import InvoiceStatus, PaymentRail


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Invoice(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One billing period's charge to one fleet.

    **A historical document, not a view.** Every rate that produced it is copied
    onto the row at issue, so re-reading a six-month-old invoice returns what
    was actually charged — not what today's rate card would charge. Deriving the
    tax at read time would mean an issued invoice silently changing when a rate
    does, which is the kind of thing that is discovered during an audit.

    Money is integer minor units (pesewas) throughout, and never a float.
    """

    __tablename__ = "invoices"
    __table_args__ = (
        # A fleet's accountant quotes this number in an email; it must be theirs
        # alone and it must not repeat.
        UniqueConstraint("tenant_id", "number", name="uq_invoices_tenant_number"),
        # One invoice per fleet per period — the guard that stops a retried
        # nightly job from billing a month twice.
        UniqueConstraint(
            "tenant_id", "period_start", name="uq_invoices_tenant_period"
        ),
        Index("ix_invoices_tenant_status", "tenant_id", "status"),
    )

    #: Human-facing, allocated at issue: "FO-2026-0001". Not the UUID — a UUID
    #: in the sentence "please reference invoice X" is a support call.
    number: Mapped[str | None] = mapped_column(String(30), nullable=True)

    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="RESTRICT"), nullable=True
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)

    status: Mapped[InvoiceStatus] = mapped_column(
        str_enum(InvoiceStatus, "invoice_status"),
        default=InvoiceStatus.DRAFT,
        nullable=False,
    )
    currency: Mapped[str] = mapped_column(
        String(3), default="GHS", server_default="GHS", nullable=False
    )

    # --- What is owed -----------------------------------------------------
    #: The subscription itself.
    subscription_minor: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    #: Dispatches beyond the plan's allowance.
    overage_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: Provider spend passed through explicitly — never bundled into the
    #: dispatch price, so a fleet can always see what it is paying for.
    pass_through_minor: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    subtotal_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # --- Tax, itemised ----------------------------------------------------
    # Three lines because Ghana has three, and because NHIL and GETFund became
    # reclaimable as input tax in the 2026 reform: a fleet given one blended
    # line cannot reclaim the 5%. All three are charged on the same base.
    vat_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    nhil_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    getfund_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: The rates this invoice was raised at, frozen. See the class docstring.
    vat_rate_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    nhil_rate_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    getfund_rate_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    total_minor: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # --- Withholding tax --------------------------------------------------
    #: What we expect the customer to withhold and remit to the GRA on our
    #: behalf. Not a discount and not a debt — see ``PaymentReceived``.
    wht_rate_bps: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    #: True when the invoice was raised grossed-up, making the withholding the
    #: fleet's cost rather than a silent cut of ours.
    grossed_up: Mapped[bool] = mapped_column(
        default=False, server_default="false", nullable=False
    )

    # --- FX evidence ------------------------------------------------------
    # We price in cedis, so a depreciation cuts our real revenue directly. This
    # is not used to convert anything — it is the evidence behind a contractual
    # re-index conversation.
    usd_equivalent_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fx_rate_used: Mapped[float | None] = mapped_column(Numeric(12, 6), nullable=True)

    issued_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    due_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    #: Ghana now requires non-resident digital providers to issue E-VAT invoices
    #: through the GRA. Carried but not integrated — that needs credentials we
    #: do not have — so adding it later is not a migration on live invoices.
    evat_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: A PSP object id, if one ever exists. Nullable because on the rail we
    #: actually ship, there is no PSP and never was.
    external_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)

    @property
    def tax_total_minor(self) -> int:
        return self.vat_minor + self.nhil_minor + self.getfund_minor


class PaymentReceived(TenantScoped, UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Money that arrived against an invoice.

    Separate from the invoice because one invoice can be settled by several
    payments, and because *how* money arrived is a different fact from what was
    owed — the fact that lets us change rails without touching what is billed.
    """

    __tablename__ = "payments_received"
    __table_args__ = (
        Index("ix_payments_received_invoice", "tenant_id", "invoice_id"),
    )

    invoice_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invoices.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), default="GHS", server_default="GHS", nullable=False
    )
    rail: Mapped[PaymentRail] = mapped_column(
        str_enum(PaymentRail, "payment_rail"),
        default=PaymentRail.BANK_TRANSFER,
        nullable=False,
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    #: The customer's transfer reference, so a payment can be matched to a bank
    #: statement by a human — which, on the rail we ship, is exactly how it is
    #: matched.
    reference: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # --- Withholding tax --------------------------------------------------
    #: Tax the customer withheld and remitted to the GRA on our behalf. Present
    #: with a certificate, this is **settled money** — the invoice reaches PAID
    #: on ``amount_minor + wht_amount_minor``. Without the certificate the same
    #: short payment is a genuine shortfall and the invoice stays PART_PAID,
    #: because the difference between the two is a piece of paper we can show a
    #: tax authority.
    wht_amount_minor: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    wht_certificate_ref: Mapped[str | None] = mapped_column(
        String(120), nullable=True
    )

    #: Who recorded it. Collection is manual by design on the default rail, so
    #: every payment row has a person behind it and should say so.
    recorded_by: Mapped[str] = mapped_column(
        String(64), default="unknown", server_default="unknown", nullable=False
    )

    @property
    def settled_minor(self) -> int:
        """What this payment discharges from the invoice.

        The withheld tax counts only when evidenced. A customer who pays 80% and
        sends a certificate has settled 100%; one who simply pays 80% has paid
        80%, and calling that settled would write off real revenue on trust.
        """
        if self.wht_certificate_ref:
            return self.amount_minor + self.wht_amount_minor
        return self.amount_minor
