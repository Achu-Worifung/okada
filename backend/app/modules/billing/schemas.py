"""What the console shows a fleet about money.

Read-only. Nothing a fleet does in the console changes what it owes — invoices
are drafted by the nightly job and settled by somebody recording a transfer that
arrived — so there is no update schema here and that absence is deliberate.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.modules.enums import (
    BillingInterval,
    BillingMode,
    InvoiceStatus,
    PaymentRail,
    PlanTier,
    TenantStatus,
)


class TaxLine(BaseModel):
    """One of Ghana's three charges, named and rated.

    Itemised because NHIL and GETFund became reclaimable as input tax in the
    2026 reform: a fleet shown one blended 20% figure cannot reclaim the 5%.
    """

    label: str
    rate_bps: int
    amount_minor: int


class InvoiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    number: str | None
    status: InvoiceStatus
    currency: str
    period_start: date
    period_end: date

    subscription_minor: int
    overage_minor: int
    pass_through_minor: int
    subtotal_minor: int
    tax_lines: list[TaxLine]
    tax_total_minor: int
    total_minor: int
    #: What has actually been discharged, counting evidenced withholding tax.
    settled_minor: int

    issued_at: datetime | None
    due_at: datetime | None


class PaymentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    amount_minor: int
    currency: str
    rail: PaymentRail
    received_at: datetime
    reference: str | None
    wht_amount_minor: int
    wht_certificate_ref: str | None


class PlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    tier: PlanTier
    price_minor: int
    currency: str
    billing_interval: BillingInterval
    included_dispatches: int
    max_active_riders: int | None
    max_console_seats: int | None
    feature_api_access: bool
    feature_masked_calls: bool
    feature_whatsapp: bool
    feature_managed_sms: bool
    feature_premium_geocoding: bool
    feature_analytics: bool


class BillingOverview(BaseModel):
    """The billing page.

    Carries ``payment_instructions`` because on the rail we actually ship there
    is nothing to click: an overdue invoice is a reminder *with the account
    details on it*, not a dunning threat with a broken card form.
    """

    billing_mode: BillingMode
    tenant_status: TenantStatus
    plan: PlanRead | None
    #: None for a reseller, who is billed by nobody here.
    current: InvoiceRead | None
    #: This month's provider spend against the fleet's cap, from Slice 6.
    provider_spend_minor: int
    provider_budget_minor: int | None
    payment_instructions: str | None
