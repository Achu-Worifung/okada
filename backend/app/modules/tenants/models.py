"""The fleet and the plan it is on."""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, str_enum
from app.core.mixins import TimestampMixin, UUIDPrimaryKeyMixin
from app.modules.enums import (
    BillingInterval,
    BillingMode,
    PlanTier,
    SenderIdStatus,
    TenantStatus,
)


class Plan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """What a fleet pays, and what that entitles it to.

    **Prices are data, not constants, and they are GHS-native.** Both of those
    are deliberate. The pivot's original pricing lost money on every dispatch
    because it was derived from a provider cost table that turned out to be
    wrong by two orders of magnitude, so a price that lives in code is a price
    nobody re-derives. And a Ghanaian SME sees one number in its own currency:
    quoting USD to a company whose bank blocks foreign card payments is asking
    for the objection twice.

    Pricing in cedis moves foreign-exchange risk from the customer onto us,
    which is a real cost and an accepted one. ``fx_reference_rate`` and
    ``usd_reference_minor`` record what the price was set against so a
    contractual re-index is a data change rather than a migration.
    """

    __tablename__ = "plans"

    name: Mapped[str] = mapped_column(String(60), nullable=False)
    tier: Mapped[PlanTier] = mapped_column(
        str_enum(PlanTier, "plan_tier"), nullable=False
    )

    # Minor units (pesewas) and never a float: money in a float is a rounding
    # error waiting to be argued about on an invoice.
    price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(
        String(3), default="GHS", server_default="GHS", nullable=False
    )
    billing_interval: Mapped[BillingInterval] = mapped_column(
        str_enum(BillingInterval, "billing_interval"),
        default=BillingInterval.MONTHLY,
        nullable=False,
    )

    # --- Allowances -------------------------------------------------------
    included_dispatches: Mapped[int] = mapped_column(Integer, nullable=False)
    overage_per_dispatch_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    max_active_riders: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_console_seats: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # --- Entitlements -----------------------------------------------------
    # Flags rather than a jsonb blob: each one gates a code path that spends
    # money on a provider, and a typo in a jsonb key fails open.
    feature_api_access: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    feature_masked_calls: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    feature_whatsapp: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    feature_managed_sms: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    feature_premium_geocoding: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    feature_analytics: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    # --- Tax --------------------------------------------------------------
    # Basis points, so 1500 = 15%. Ghana charges VAT on non-resident digital
    # services with no registration threshold, on B2B as well as B2C.
    #
    # Three components rather than one blended 20%, and the split is not
    # cosmetic. Ghana's VAT Act 2025 (in force 1 January 2026) is VAT 15% +
    # NHIL 2.5% + GETFund 2.5% — all on the same base, now that the reform
    # removed cascading and repealed the 1% COVID levy — and it made NHIL and
    # GETFund **reclaimable as input tax** for the first time. A fleet handed a
    # single "VAT 20%" line therefore cannot reclaim the 5%, which is a real
    # cost to them and an avoidable one to us.
    vat_rate_bps: Mapped[int] = mapped_column(
        Integer, default=1500, server_default="1500", nullable=False
    )
    nhil_rate_bps: Mapped[int] = mapped_column(
        Integer, default=250, server_default="250", nullable=False
    )
    getfund_rate_bps: Mapped[int] = mapped_column(
        Integer, default=250, server_default="250", nullable=False
    )
    # Whether a SaaS subscription is a royalty, a service fee or a technical
    # fee is genuinely arguable, and Ghana withholds 15%, 20% and 25% on those
    # respectively — a ten-point spread on every invoice. So it is data set once
    # counsel characterises it, not a constant someone guessed.
    wht_rate_bps: Mapped[int] = mapped_column(
        Integer, default=1500, server_default="1500", nullable=False
    )
    # When true the invoice carries the grossed-up amount, making withholding
    # tax the fleet's cost rather than a silent cut of ours.
    gross_up: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    # --- FX reference -----------------------------------------------------
    # What this cedi price was set against, and when. Not used to convert
    # anything at runtime: it is the evidence behind a re-index conversation.
    usd_reference_minor: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fx_reference_rate: Mapped[float | None] = mapped_column(
        Numeric(12, 6), nullable=True
    )
    fx_reviewed_at: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Off the price list — a design-partner or legacy plan stays valid for the
    # tenants on it without being sellable to anyone new.
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", nullable=False
    )

    @property
    def tax_rate_bps(self) -> int:
        """The effective rate a customer actually pays — 20% today.

        Derived rather than stored so the components stay the single source of
        truth: a total that could drift from its own parts is a total somebody
        will eventually have to reconcile by hand.
        """
        return self.vat_rate_bps + self.nhil_rate_bps + self.getfund_rate_bps


class Tenant(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One licensed Ghanaian fleet.

    Note what this record does *not* contain: no fare, no rider wage, no
    settlement account, no courier licence of our own. What it does contain is
    the fleet's licence and insurance references — the evidence that we checked
    who the operator is before handing them dispatch software, which is what
    makes "we licence software, they carry the goods" a fact rather than a
    claim (risk A9).
    """

    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(String(120), nullable=False)
    # Becomes the console subdomain, so it is URL-safe and immutable in
    # practice: changing it breaks every bookmark the fleet has.
    slug: Mapped[str] = mapped_column(
        String(63), unique=True, index=True, nullable=False
    )
    legal_name: Mapped[str | None] = mapped_column(String(200), nullable=True)

    country_code: Mapped[str] = mapped_column(
        String(2), default="GH", server_default="GH", nullable=False
    )
    currency: Mapped[str] = mapped_column(
        String(3), default="GHS", server_default="GHS", nullable=False
    )
    timezone: Mapped[str] = mapped_column(
        String(64), default="Africa/Accra", server_default="Africa/Accra", nullable=False
    )

    status: Mapped[TenantStatus] = mapped_column(
        str_enum(TenantStatus, "tenant_status"),
        default=TenantStatus.TRIAL,
        nullable=False,
    )

    # --- Billing ----------------------------------------------------------
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="RESTRICT"), index=True, nullable=True
    )
    billing_mode: Mapped[BillingMode] = mapped_column(
        str_enum(BillingMode, "billing_mode"),
        default=BillingMode.DIRECT,
        nullable=False,
    )
    # A payment-service-provider customer id, if this tenant ever has one.
    # Nullable and expected to stay so for most: the default collection path is
    # an invoice paid by bank transfer, with no PSP object anywhere.
    billing_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # --- Provider spend ---------------------------------------------------
    # A ceiling on what this tenant can cost us in SMS, geocoding and call
    # minutes in a month. One fleet's bulk import of five thousand jobs must not
    # be able to spend four figures of our money overnight. Essential sends — a
    # recipient's handover code on a live delivery — are never cut by it: the
    # cap degrades comms policy, it never strands a package.
    monthly_provider_budget_minor: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )

    # --- Branding ---------------------------------------------------------
    # Read by the console shell and the public tracking page, so a fleet's
    # customer sees the fleet's brand rather than ours. The cheapest, most
    # visible thing we sell.
    logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    primary_color: Mapped[str | None] = mapped_column(String(9), nullable=True)
    app_display_name: Mapped[str | None] = mapped_column(String(60), nullable=True)
    support_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # --- SMS sender ID ----------------------------------------------------
    sms_sender_id: Mapped[str | None] = mapped_column(String(11), nullable=True)
    sms_sender_id_status: Mapped[SenderIdStatus] = mapped_column(
        str_enum(SenderIdStatus, "sender_id_status"),
        default=SenderIdStatus.NONE,
        nullable=False,
    )
    sms_sender_id_applied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # --- Compliance record ------------------------------------------------
    # Collected at onboarding and diarised. The expiry matters as much as the
    # number: onboarding an operator whose licence has lapsed weakens the
    # "we only licence software" position exactly when it would be tested.
    courier_licence_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    licence_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    insurance_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)

    @property
    def is_dispatch_allowed(self) -> bool:
        """Whether new jobs may be booked.

        A suspended fleet cannot book new work; everything already in flight
        finishes regardless, which is enforced where deliveries transition
        rather than here.
        """
        return self.status is not TenantStatus.SUSPENDED
