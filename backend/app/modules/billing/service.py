"""Drafting invoices, taxing them correctly, and settling them.

Three things here are load-bearing rather than mechanical:

**Tax is three lines on one base.** Ghana's VAT Act 2025 is VAT 15% + NHIL 2.5%
+ GETFund 2.5%, all charged on the net — the 2026 reform removed cascading and
repealed the COVID levy — and it made the two levies reclaimable as input tax.
A blended 20% line is arithmetically right and practically useless to the fleet.

**Withholding tax means a settled invoice can be short.** A Ghanaian company
paying a non-resident withholds at source and remits to the GRA. So "less money
arrived than we invoiced" is the *normal* outcome, not a delinquency, and the
certificate is what separates the two.

**A dispatch is billed on completion, never on creation.** Never charge a fleet
for a job that failed.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import TYPE_CHECKING

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.core.tenancy import active_tenant_id
from app.modules.billing.models import Invoice, PaymentReceived
from app.modules.enums import (
    BillingInterval,
    BillingMode,
    DeliveryStatus,
    InvoiceStatus,
    PaymentRail,
    TenantStatus,
    UsageKind,
)
from app.modules.metering.models import UsageEvent
from app.modules.tenants.models import Plan, Tenant

logger = get_logger(__name__)

if TYPE_CHECKING:
    from app.modules.billing.schemas import InvoiceRead

#: How long a fleet has to make a bank transfer. Generous on purpose: collection
#: is manual by design, and a due date that expires before a Ghanaian bank's own
#: processing would make every customer permanently late on paper.
PAYMENT_TERMS_DAYS = 21

_MONTHS_BY_INTERVAL = {
    BillingInterval.MONTHLY: 1,
    BillingInterval.QUARTERLY: 3,
    BillingInterval.ANNUAL: 12,
}


@dataclass(frozen=True, slots=True)
class Period:
    start: date
    end: date


def period_for(anchor: date, interval: BillingInterval) -> Period:
    """The billing period containing ``anchor``.

    Quarterly and annual are first-class rather than a discount: fewer
    collection events against a manual rail is the point of them.
    """
    months = _MONTHS_BY_INTERVAL[interval]
    index = (anchor.month - 1) // months * months + 1
    start = date(anchor.year, index, 1)
    end_month = index + months
    end_year = start.year + (end_month - 1) // 12
    end_month = (end_month - 1) % 12 + 1
    return Period(start=start, end=date(end_year, end_month, 1) - timedelta(days=1))


class BillingService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # -- drafting ---------------------------------------------------------

    async def draft_for_period(self, period: Period) -> Invoice | None:
        """The invoice for one fleet for one period, or None if it is not billed.

        Returns the existing draft when there is one, so the nightly job is
        safe to re-run: aggregation is additive and a second pass on the same
        period must not produce a second invoice.
        """
        tenant = await self._tenant()
        if tenant.billing_mode is BillingMode.RESELLER:
            # A reseller is the merchant locally and remits to us; they are
            # billed by nobody here. The code must never assume every tenant
            # has an invoice (risk A7).
            logger.info("billing_skipped_reseller", tenant_id=str(tenant.id))
            return None

        plan = await self._session.get(Plan, tenant.plan_id) if tenant.plan_id else None
        if plan is None:
            logger.warning("billing_skipped_no_plan", tenant_id=str(tenant.id))
            return None

        invoice = await self._existing_draft(period)
        if invoice is None:
            invoice = Invoice(
                plan_id=plan.id,
                period_start=period.start,
                period_end=period.end,
                currency=plan.currency,
                subscription_minor=plan.price_minor,
            )
            self._session.add(invoice)
            await self._session.flush()

        invoice.overage_minor = await self._overage_minor(invoice, plan, period)
        invoice.pass_through_minor = await self._pass_through_minor(invoice, period)
        _apply_tax(invoice, plan)
        await self._session.flush()
        return invoice

    async def issue(self, invoice: Invoice) -> Invoice:
        """DRAFT → OPEN. Allocates the number and freezes the dates."""
        if invoice.status is not InvoiceStatus.DRAFT:
            raise ConflictError("Only a draft invoice can be issued.")
        if invoice.total_minor <= 0:
            raise ConflictError("An invoice with nothing on it cannot be issued.")

        now = datetime.now(UTC)
        invoice.number = await self._next_number(invoice.period_start.year)
        invoice.status = InvoiceStatus.OPEN
        invoice.issued_at = now
        invoice.due_at = now + timedelta(days=PAYMENT_TERMS_DAYS)
        await self._session.flush()
        return invoice

    # -- settlement -------------------------------------------------------

    async def record_payment(
        self,
        invoice_id: uuid.UUID,
        *,
        amount_minor: int,
        rail: PaymentRail = PaymentRail.BANK_TRANSFER,
        reference: str | None = None,
        wht_amount_minor: int = 0,
        wht_certificate_ref: str | None = None,
        received_at: datetime | None = None,
        recorded_by: str = "unknown",
    ) -> Invoice:
        """Apply money to an invoice and recompute where it stands.

        The B1 path, and note what is *not* in it: no PSP, no card, no
        redirect, no webhook. Somebody made a bank transfer and somebody else
        wrote it down.
        """
        invoice = await self._session.get(Invoice, invoice_id)
        if invoice is None:
            raise NotFoundError("Invoice not found.")
        if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.VOID):
            raise ConflictError(
                "Only an issued invoice can take a payment.",
                details={"status": invoice.status},
            )
        if amount_minor <= 0:
            raise ConflictError("A payment must be for more than nothing.")

        self._session.add(
            PaymentReceived(
                invoice_id=invoice.id,
                amount_minor=amount_minor,
                currency=invoice.currency,
                rail=rail,
                reference=reference,
                wht_amount_minor=wht_amount_minor,
                wht_certificate_ref=wht_certificate_ref,
                received_at=received_at or datetime.now(UTC),
                recorded_by=recorded_by,
            )
        )
        await self._session.flush()
        return await self._resettle(invoice)

    async def _resettle(self, invoice: Invoice) -> Invoice:
        settled = await self.settled_minor(invoice.id)
        if settled >= invoice.total_minor:
            invoice.status = InvoiceStatus.PAID
        elif settled > 0:
            invoice.status = InvoiceStatus.PART_PAID
        await self._session.flush()
        return invoice

    async def settled_minor(self, invoice_id: uuid.UUID) -> int:
        """What has been discharged, counting evidenced withholding tax.

        Summed in Python rather than SQL because ``settled_minor`` on the
        payment owns the certificate rule, and expressing that rule twice — once
        here as a CASE expression — is how the two come to disagree.
        """
        found = await self._session.execute(
            select(PaymentReceived).where(PaymentReceived.invoice_id == invoice_id)
        )
        return sum(p.settled_minor for p in found.scalars().all())

    # -- reading ----------------------------------------------------------

    async def list_invoices(self, *, limit: int = 50) -> list[Invoice]:
        found = await self._session.execute(
            select(Invoice).order_by(Invoice.period_start.desc()).limit(limit)
        )
        return list(found.scalars().all())

    async def get(self, invoice_id: uuid.UUID) -> Invoice:
        invoice = await self._session.get(Invoice, invoice_id)
        if invoice is None:
            # Another fleet's invoice is already invisible here, so this is a
            # 404 for both "no such invoice" and "not yours".
            raise NotFoundError("Invoice not found.")
        return invoice

    # -- internals --------------------------------------------------------

    async def _tenant(self) -> Tenant:
        tenant = await self._session.get(Tenant, active_tenant_id())
        if tenant is None:  # pragma: no cover - a bound tenant always exists
            raise NotFoundError("Fleet not found.")
        return tenant

    async def _existing_draft(self, period: Period) -> Invoice | None:
        found = await self._session.execute(
            select(Invoice).where(Invoice.period_start == period.start)
        )
        return found.scalar_one_or_none()

    async def _overage_minor(
        self, invoice: Invoice, plan: Plan, period: Period
    ) -> int:
        """Completed dispatches beyond the plan's allowance.

        Counted from deliveries that actually reached DELIVERED — a fleet is
        never billed for a job that failed — and only those inside the period.
        """
        from app.modules.deliveries.models import Delivery

        start, end = _bounds(period)
        found = await self._session.execute(
            select(func.count(Delivery.id)).where(
                Delivery.status == DeliveryStatus.DELIVERED,
                Delivery.delivered_at >= start,
                Delivery.delivered_at <= end,
            )
        )
        completed = int(found.scalar_one())
        billable = max(0, completed - plan.included_dispatches)
        return billable * plan.overage_per_dispatch_minor

    async def _pass_through_minor(self, invoice: Invoice, period: Period) -> int:
        """Provider spend billed on explicitly, never bundled.

        Claims the usage rows as it goes, so a re-run of the nightly job cannot
        bill the same texts twice and a later period cannot re-bill this one's.
        """
        start, end = _bounds(period)
        found = await self._session.execute(
            select(UsageEvent).where(
                UsageEvent.occurred_at >= start,
                UsageEvent.occurred_at <= end,
                UsageEvent.kind != UsageKind.GEOCODE,  # free, and not passed on
                (UsageEvent.invoice_id.is_(None))
                | (UsageEvent.invoice_id == invoice.id),
            )
        )
        rows = list(found.scalars().all())
        for row in rows:
            row.invoice_id = invoice.id
        return sum(r.provider_cost_minor for r in rows)

    async def _next_number(self, year: int) -> str:
        """``FO-2026-0001``, per fleet, per year.

        Allocated at issue rather than at draft: a draft that is never issued
        must not burn a number, or the sequence a customer sees has gaps they
        will ask about.
        """
        found = await self._session.execute(
            select(func.count(Invoice.id)).where(
                Invoice.number.is_not(None),
                func.extract("year", Invoice.period_start) == year,
            )
        )
        return f"FO-{year}-{int(found.scalar_one()) + 1:04d}"


    # -- the console's view ------------------------------------------------

    async def to_read(self, invoice: Invoice) -> InvoiceRead:
        """One invoice, with its tax itemised and its settlement resolved."""
        from app.modules.billing.schemas import InvoiceRead, TaxLine

        return InvoiceRead(
            id=invoice.id,
            number=invoice.number,
            status=invoice.status,
            currency=invoice.currency,
            period_start=invoice.period_start,
            period_end=invoice.period_end,
            subscription_minor=invoice.subscription_minor,
            overage_minor=invoice.overage_minor,
            pass_through_minor=invoice.pass_through_minor,
            subtotal_minor=invoice.subtotal_minor,
            tax_lines=[
                TaxLine(label="VAT", rate_bps=invoice.vat_rate_bps,
                        amount_minor=invoice.vat_minor),
                TaxLine(label="NHIL", rate_bps=invoice.nhil_rate_bps,
                        amount_minor=invoice.nhil_minor),
                TaxLine(label="GETFund", rate_bps=invoice.getfund_rate_bps,
                        amount_minor=invoice.getfund_minor),
            ],
            tax_total_minor=invoice.tax_total_minor,
            total_minor=invoice.total_minor,
            settled_minor=await self.settled_minor(invoice.id),
            issued_at=invoice.issued_at,
            due_at=invoice.due_at,
        )

    async def payments_for(self, invoice_id: uuid.UUID) -> list[PaymentReceived]:
        found = await self._session.execute(
            select(PaymentReceived)
            .where(PaymentReceived.invoice_id == invoice_id)
            .order_by(PaymentReceived.received_at)
        )
        return list(found.scalars().all())

    # -- dunning -----------------------------------------------------------

    async def mark_overdue(self, now: datetime | None = None) -> bool:
        """Move a fleet whose invoice has passed its due date to PAST_DUE.

        Returns whether anything changed. **PAST_DUE does not stop dispatch.**
        A fleet whose customers' parcels are stranded over an invoice dispute
        will never renew, and word travels fast in a small market — so this
        makes the console read-only and shows a banner, and nothing else, for
        the grace period.
        """
        now = now or datetime.now(UTC)
        tenant = await self._tenant()
        if tenant.status not in (TenantStatus.ACTIVE, TenantStatus.TRIAL):
            return False

        found = await self._session.execute(
            select(Invoice).where(
                Invoice.status.in_((InvoiceStatus.OPEN, InvoiceStatus.PART_PAID)),
                Invoice.due_at.is_not(None),
            )
        )
        for invoice in found.scalars().all():
            due = invoice.due_at
            if due.tzinfo is None:  # SQLite hands back naive datetimes
                due = due.replace(tzinfo=UTC)
            if due < now:
                tenant.status = TenantStatus.PAST_DUE
                await self._session.flush()
                logger.info("tenant_past_due", tenant_id=str(tenant.id))
                return True
        return False


def _bounds(period: Period) -> tuple[datetime, datetime]:
    """The period as an inclusive datetime range, in UTC."""
    return (
        datetime.combine(period.start, datetime.min.time(), tzinfo=UTC),
        datetime.combine(period.end, datetime.max.time(), tzinfo=UTC),
    )


def _apply_tax(invoice: Invoice, plan: Plan) -> None:
    """Compute the subtotal, the three tax lines and the total.

    All three levies are charged on the same base. That is a 2026 change — the
    reform removed the cascading that used to compound them — and getting it
    wrong the old way would overcharge every customer.
    """
    subtotal = (
        invoice.subscription_minor + invoice.overage_minor + invoice.pass_through_minor
    )
    if plan.gross_up and plan.wht_rate_bps:
        # Raised so that after the customer withholds, what reaches us is the
        # price we meant to charge. Withholding then costs the fleet rather
        # than silently costing us.
        subtotal = round(subtotal * 10_000 / (10_000 - plan.wht_rate_bps))

    invoice.subtotal_minor = subtotal
    invoice.vat_rate_bps = plan.vat_rate_bps
    invoice.nhil_rate_bps = plan.nhil_rate_bps
    invoice.getfund_rate_bps = plan.getfund_rate_bps
    invoice.wht_rate_bps = plan.wht_rate_bps
    invoice.grossed_up = plan.gross_up

    invoice.vat_minor = round(subtotal * plan.vat_rate_bps / 10_000)
    invoice.nhil_minor = round(subtotal * plan.nhil_rate_bps / 10_000)
    invoice.getfund_minor = round(subtotal * plan.getfund_rate_bps / 10_000)
    invoice.total_minor = subtotal + invoice.tax_total_minor

    if plan.fx_reference_rate:
        invoice.fx_rate_used = plan.fx_reference_rate
        invoice.usd_equivalent_minor = round(
            invoice.total_minor / float(plan.fx_reference_rate)
        )
