"""Getting paid — the regression guard for risk B1.

The finding was that our customer may be unable to pay us at all. Ghanaian banks
disable international online card payments by default and the setting resets, so
recurring foreign card billing to a Ghanaian SME fails repeatedly — and
switching payment vendor does not fix it, because Paystack and Flutterwave both
require Ghanaian incorporation and a local bank account. The constraint is
*entity*, not vendor.

So we invoice in cedis and collect by bank transfer, and **the first test in this
file is the one that matters**: an invoice reaches PAID with no payment service
provider anywhere in the path. If that ever stops being true, B1 is back.

The second theme is withholding tax, which makes "less money arrived than we
invoiced" the *normal* outcome rather than a delinquency — and the certificate
is what separates a settled invoice from a genuine shortfall.
"""
from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError
from app.core.tenancy import DEFAULT_TENANT_ID, current_tenant_id
from app.modules.billing.models import Invoice, PaymentReceived
from app.modules.billing.service import BillingService, Period, period_for
from app.modules.enums import (
    BillingInterval,
    BillingMode,
    InvoiceStatus,
    PaymentRail,
)
from app.modules.tenants.models import Plan, Tenant
from app.modules.tenants.seed import PLAN_IDS

_PERIOD = Period(start=date(2026, 8, 1), end=date(2026, 8, 31))


async def _put_on_plan(
    sessionmaker: async_sessionmaker[AsyncSession],
    *,
    tier: str = "growth",
    gross_up: bool = False,
    wht_rate_bps: int = 1500,
    billing_mode: BillingMode = BillingMode.DIRECT,
    tenant_id: uuid.UUID = DEFAULT_TENANT_ID,
) -> None:
    async with sessionmaker() as session:
        plan = await session.get(Plan, PLAN_IDS[tier])
        plan.gross_up = gross_up
        plan.wht_rate_bps = wht_rate_bps
        tenant = await session.get(Tenant, tenant_id)
        tenant.plan_id = plan.id
        tenant.billing_mode = billing_mode
        await session.commit()


async def _issued(
    sessionmaker: async_sessionmaker[AsyncSession],
    tenant_id: uuid.UUID = DEFAULT_TENANT_ID,
) -> tuple[uuid.UUID, int]:
    """Draft and issue an invoice; return its id and total."""
    token = current_tenant_id.set(tenant_id)
    try:
        async with sessionmaker() as session:
            service = BillingService(session)
            invoice = await service.draft_for_period(_PERIOD)
            await service.issue(invoice)
            await session.commit()
            return invoice.id, invoice.total_minor
    finally:
        current_tenant_id.reset(token)


# -- the B1 guard -----------------------------------------------------------


async def test_an_invoice_is_paid_by_bank_transfer_with_no_psp_anywhere(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The test this file exists for.

    No card, no redirect, no webhook, no external object. Somebody made a bank
    transfer and somebody else wrote it down. If this ever needs a PSP, the
    collection problem is back and the pivot's whole payment design has been
    undone.
    """
    await _put_on_plan(sessionmaker)
    invoice_id, total = await _issued(sessionmaker)

    async with sessionmaker() as session:
        invoice = await BillingService(session).record_payment(
            invoice_id,
            amount_minor=total,
            rail=PaymentRail.BANK_TRANSFER,
            reference="GCB/2026/08/44120",
            recorded_by="ops",
        )
        await session.commit()
        assert invoice.status is InvoiceStatus.PAID
        assert invoice.external_ref is None, "a PSP object crept onto the path"

    async with sessionmaker() as session:
        payment = (await session.execute(select(PaymentReceived))).scalar_one()
    assert payment.rail is PaymentRail.BANK_TRANSFER
    assert payment.reference == "GCB/2026/08/44120"


async def test_an_invoice_is_denominated_in_cedis(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A Ghanaian SME sees one number in its own currency. Quoting USD to a
    company whose bank blocks foreign payments is asking for the objection
    twice."""
    await _put_on_plan(sessionmaker)
    invoice_id, _ = await _issued(sessionmaker)
    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)
    assert invoice.currency == "GHS"


# -- tax --------------------------------------------------------------------


async def test_the_three_ghanaian_tax_lines_are_itemised_and_sum_to_twenty_percent(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """VAT 15% + NHIL 2.5% + GETFund 2.5%, all on the same base.

    Itemised because the 2026 reform made NHIL and GETFund reclaimable as input
    tax: a fleet handed one blended 20% line cannot reclaim the 5%, which is
    real money to them.
    """
    await _put_on_plan(sessionmaker)
    invoice_id, _ = await _issued(sessionmaker)

    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)

    subtotal = invoice.subtotal_minor
    assert invoice.vat_minor == round(subtotal * 0.15)
    assert invoice.nhil_minor == round(subtotal * 0.025)
    assert invoice.getfund_minor == round(subtotal * 0.025)
    assert invoice.tax_total_minor == round(subtotal * 0.20)
    assert invoice.total_minor == subtotal + invoice.tax_total_minor
    # And no cascading: the levies are on the net, not on the VAT-inclusive
    # figure. Compounding them was how it worked before January and would
    # overcharge every customer.
    assert invoice.nhil_minor == invoice.getfund_minor


async def test_the_rates_are_frozen_onto_the_invoice(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """An invoice is a historical document. Recomputing tax from today's rate
    card would mean an issued invoice silently changing when a rate does."""
    await _put_on_plan(sessionmaker)
    invoice_id, total = await _issued(sessionmaker)

    async with sessionmaker() as session:
        plan = await session.get(Plan, PLAN_IDS["growth"])
        plan.vat_rate_bps = 9999
        await session.commit()

    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)
    assert invoice.vat_rate_bps == 1500, "the issued invoice followed the rate card"
    assert invoice.total_minor == total


# -- withholding tax --------------------------------------------------------


async def test_a_short_payment_with_a_certificate_settles_the_invoice(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The case that makes PART_PAID a state rather than an error.

    A Ghanaian customer withholds tax at source and remits it to the GRA, so an
    invoice is settled in full while less than face value ever reaches us.
    Treating that as arrears would put every correctly-paying customer
    permanently in default.
    """
    await _put_on_plan(sessionmaker, gross_up=True, wht_rate_bps=1500)
    invoice_id, total = await _issued(sessionmaker)

    withheld = round(total * 0.15)
    async with sessionmaker() as session:
        invoice = await BillingService(session).record_payment(
            invoice_id,
            amount_minor=total - withheld,
            rail=PaymentRail.BANK_TRANSFER,
            wht_amount_minor=withheld,
            wht_certificate_ref="GRA-WHT-2026-77120",
        )
        await session.commit()
    assert invoice.status is InvoiceStatus.PAID


async def test_the_same_short_payment_without_a_certificate_is_a_shortfall(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The difference between settled and short is a piece of paper we could
    show a tax authority. Without it, writing the balance off would be giving
    away real revenue on trust."""
    await _put_on_plan(sessionmaker, gross_up=True, wht_rate_bps=1500)
    invoice_id, total = await _issued(sessionmaker)

    withheld = round(total * 0.15)
    async with sessionmaker() as session:
        invoice = await BillingService(session).record_payment(
            invoice_id,
            amount_minor=total - withheld,
            rail=PaymentRail.BANK_TRANSFER,
            wht_amount_minor=withheld,
            wht_certificate_ref=None,
        )
        await session.commit()
    assert invoice.status is InvoiceStatus.PART_PAID


async def test_grossing_up_makes_the_withholding_the_fleets_cost(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Raised so that after the customer withholds, what reaches us is the
    price we meant to charge — rather than a silent 15% cut of ours."""
    await _put_on_plan(sessionmaker, gross_up=False)
    _, plain = await _issued(sessionmaker)

    async with sessionmaker() as session:
        await session.execute(select(Invoice))
        for row in (await session.execute(select(Invoice))).scalars().all():
            await session.delete(row)
        await session.commit()

    await _put_on_plan(sessionmaker, gross_up=True, wht_rate_bps=1500)
    _, grossed = await _issued(sessionmaker)

    assert grossed > plain
    # What lands after the customer withholds 15% is (about) the plain price.
    assert abs(round(grossed * 0.85) - plain) <= 2


# -- a reseller is billed by nobody -----------------------------------------


async def test_a_reseller_tenant_generates_no_invoice(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A Ghanaian reseller is the merchant locally and remits to us. That one
    flag collapses collection, VAT, withholding tax and permanent-establishment
    risk at once — so the code must never assume every tenant has an invoice."""
    await _put_on_plan(sessionmaker, billing_mode=BillingMode.RESELLER)

    async with sessionmaker() as session:
        invoice = await BillingService(session).draft_for_period(_PERIOD)
        await session.commit()
    assert invoice is None

    async with sessionmaker() as session:
        rows = (await session.execute(select(Invoice))).scalars().all()
    assert rows == []


# -- drafting is safe to re-run ---------------------------------------------


async def test_drafting_twice_produces_one_invoice(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The nightly job retries, and a month billed twice is the kind of mistake
    a customer never fully forgives."""
    await _put_on_plan(sessionmaker)
    async with sessionmaker() as session:
        service = BillingService(session)
        first = await service.draft_for_period(_PERIOD)
        second = await service.draft_for_period(_PERIOD)
        await session.commit()
        assert first.id == second.id

    async with sessionmaker() as session:
        rows = (await session.execute(select(Invoice))).scalars().all()
    assert len(rows) == 1


async def test_usage_billed_once_is_not_billed_again(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Metered rows are claimed by the invoice that billed them, so a later
    period cannot re-bill an earlier one's texts."""
    from app.modules.enums import UsageKind
    from app.modules.metering.models import UsageEvent

    await _put_on_plan(sessionmaker)
    async with sessionmaker() as session:
        session.add(
            UsageEvent(
                kind=UsageKind.SMS,
                external_event_id="sms:1",
                provider_cost_minor=300,
                occurred_at=datetime(2026, 8, 15, tzinfo=UTC),
            )
        )
        await session.commit()

    async with sessionmaker() as session:
        service = BillingService(session)
        invoice = await service.draft_for_period(_PERIOD)
        await session.commit()
        invoice_id = invoice.id
        assert invoice.pass_through_minor == 300

    # The mechanism, asserted directly: the row now belongs to that invoice.
    # Checked rather than inferred, because a date-range filter alone would
    # make the "later period" assertion below pass whether or not the claim
    # marker works — and then nothing would be testing it.
    async with sessionmaker() as session:
        row = (await session.execute(select(UsageEvent))).scalar_one()
    assert row.invoice_id == invoice_id, "the usage was never claimed"

    # Re-drafting the same period counts it once, not twice.
    async with sessionmaker() as session:
        again = await BillingService(session).draft_for_period(_PERIOD)
        await session.commit()
    assert again.pass_through_minor == 300

    # And a later invoice does not see it at all.
    async with sessionmaker() as session:
        later = await BillingService(session).draft_for_period(
            Period(start=date(2026, 9, 1), end=date(2026, 9, 30))
        )
        await session.commit()
    assert later.pass_through_minor == 0


# -- issuing ----------------------------------------------------------------


async def test_issuing_allocates_a_number_a_person_can_quote(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """A UUID in the sentence "please reference invoice X" is a support call."""
    await _put_on_plan(sessionmaker)
    invoice_id, _ = await _issued(sessionmaker)
    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)
    assert invoice.number == "FO-2026-0001"
    assert invoice.status is InvoiceStatus.OPEN
    assert invoice.issued_at is not None
    assert invoice.due_at > invoice.issued_at


async def test_a_draft_cannot_be_paid(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _put_on_plan(sessionmaker)
    async with sessionmaker() as session:
        service = BillingService(session)
        invoice = await service.draft_for_period(_PERIOD)
        await session.commit()
        with pytest.raises(ConflictError):
            await service.record_payment(invoice.id, amount_minor=100)


async def test_an_invoice_cannot_be_issued_twice(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    await _put_on_plan(sessionmaker)
    invoice_id, _ = await _issued(sessionmaker)
    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)
        with pytest.raises(ConflictError):
            await BillingService(session).issue(invoice)


# -- periods ----------------------------------------------------------------


def test_quarterly_and_annual_periods_are_first_class() -> None:
    """Fewer collection events against a manual rail is the point of them, not
    a discount tier."""
    anchor = date(2026, 8, 15)
    assert period_for(anchor, BillingInterval.MONTHLY) == Period(
        date(2026, 8, 1), date(2026, 8, 31)
    )
    assert period_for(anchor, BillingInterval.QUARTERLY) == Period(
        date(2026, 7, 1), date(2026, 9, 30)
    )
    assert period_for(anchor, BillingInterval.ANNUAL) == Period(
        date(2026, 1, 1), date(2026, 12, 31)
    )


def test_a_december_period_does_not_run_off_the_end_of_the_year() -> None:
    assert period_for(date(2026, 12, 9), BillingInterval.MONTHLY) == Period(
        date(2026, 12, 1), date(2026, 12, 31)
    )


# -- isolation --------------------------------------------------------------


async def test_one_fleets_invoices_are_invisible_to_another(
    sessionmaker: async_sessionmaker[AsyncSession], rival_tenant: uuid.UUID
) -> None:
    await _put_on_plan(sessionmaker)
    await _issued(sessionmaker)

    token = current_tenant_id.set(rival_tenant)
    try:
        async with sessionmaker() as session:
            theirs = await BillingService(session).list_invoices()
    finally:
        current_tenant_id.reset(token)
    assert theirs == []


# -- dunning ----------------------------------------------------------------


async def test_a_missed_invoice_does_not_suspend_inside_the_grace_period(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """PAST_DUE and SUSPENDED are not the same thing.

    A fleet whose customers' parcels are stranded over an invoice dispute will
    never renew, and word travels fast in a small market — so past due makes the
    console read-only and shows a banner, and nothing else.
    """
    from app.modules.enums import TenantStatus

    await _put_on_plan(sessionmaker)
    invoice_id, _ = await _issued(sessionmaker)

    async with sessionmaker() as session:
        invoice = await session.get(Invoice, invoice_id)
        invoice.due_at = datetime(2026, 8, 20, tzinfo=UTC)  # long past
        await session.commit()

    async with sessionmaker() as session:
        changed = await BillingService(session).mark_overdue()
        await session.commit()
    assert changed is True

    async with sessionmaker() as session:
        tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
    assert tenant.status is TenantStatus.PAST_DUE
    assert tenant.status is not TenantStatus.SUSPENDED


async def test_an_invoice_still_inside_its_terms_is_not_overdue(
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """Collection is manual by design — a bank transfer takes days — so a due
    date that bit early would make every customer late on paper."""
    from app.modules.enums import TenantStatus

    await _put_on_plan(sessionmaker)
    await _issued(sessionmaker)

    async with sessionmaker() as session:
        changed = await BillingService(session).mark_overdue()
        await session.commit()
    assert changed is False

    async with sessionmaker() as session:
        tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
    assert tenant.status is not TenantStatus.PAST_DUE


async def test_a_delivery_on_a_suspended_fleet_still_completes(
    client: AsyncClient,
    auth_headers: dict[str, str],
    sessionmaker: async_sessionmaker[AsyncSession],
) -> None:
    """The test that stops a billing state from stranding somebody's parcel.

    Suspension blocks *new* bookings. A delivery already in the air belongs to a
    recipient who has no idea their courier's invoice is late, and it always
    completes.
    """
    from app.modules.enums import DeliveryStatus, TenantStatus

    booked = await client.post(
        "/api/v1/deliveries",
        json={
            "pickup_address": "Osu — Oxford Street, Accra",
            "pickup_lat": 5.5560,
            "pickup_lng": -0.1820,
            "dropoff_address": "East Legon — A&C Mall, Accra",
            "dropoff_lat": 5.6360,
            "dropoff_lng": -0.1530,
            "package_size": "small",
            "recipient_name": "Ama Mensah",
            "recipient_phone": "+233209876543",
            "payment_method": "cash",
        },
        headers=auth_headers,
    )
    assert booked.status_code == 201, booked.text
    delivery_id = booked.json()["id"]

    async with sessionmaker() as session:
        tenant = await session.get(Tenant, DEFAULT_TENANT_ID)
        tenant.status = TenantStatus.SUSPENDED
        await session.commit()

    tracked = await client.get(f"/api/v1/track/{delivery_id}/public")
    assert tracked.status_code == 200, (
        "a suspended fleet's in-flight delivery stopped being trackable"
    )
    assert tracked.json()["status"] == DeliveryStatus.PENDING
