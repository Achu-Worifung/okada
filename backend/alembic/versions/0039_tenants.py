"""tenants and plans

Revision ID: 0039_tenants
Revises: 0038_drop_marketplace
Create Date: 2026-09-02

The first structural migration of multi-tenancy: the two tables that are *not*
tenant-scoped, because they are what everything else is scoped to.

A tenant is one licensed Ghanaian fleet. Note what the record does not hold —
no fare, no rider wage, no settlement account, no courier licence of our own —
and what it does: the fleet's licence and insurance references, which are the
evidence that we checked who the operator is before handing them dispatch
software.

This migration also seeds the deployment's existing data onto a single tenant
under a fixed, well-known id. ``0041`` backfills every operational row onto it.
Nothing is lost and nothing moves.

Plan prices seeded here are **placeholders with the right shape**: cedis in
minor units, VAT-inclusive, and four tiers whose paid features are exactly the
ones that cost real money per use. They must be re-derived against signed SMS
aggregator rates before anyone is quoted.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.modules.tenants.seed import seed_default_tenant, seed_plans

revision: str = "0039_tenants"
down_revision: str | Sequence[str] | None = "0038_drop_marketplace"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_STATUS = ("trial", "active", "past_due", "suspended", "churned")
_BILLING_MODE = ("direct", "reseller")
_PLAN_TIER = ("starter", "growth", "pro", "pro_max")
_BILLING_INTERVAL = ("monthly", "quarterly", "annual")
_SENDER_ID_STATUS = ("none", "pending", "approved", "rejected")


def upgrade() -> None:
    plan_tier = sa.Enum(*_PLAN_TIER, name="plan_tier")
    billing_interval = sa.Enum(*_BILLING_INTERVAL, name="billing_interval")
    tenant_status = sa.Enum(*_TENANT_STATUS, name="tenant_status")
    billing_mode = sa.Enum(*_BILLING_MODE, name="billing_mode")
    sender_id_status = sa.Enum(*_SENDER_ID_STATUS, name="sender_id_status")

    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("tier", plan_tier, nullable=False),
        # Minor units (pesewas), never a float: money in a float is a rounding
        # error waiting to be argued about on an invoice.
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), server_default="GHS", nullable=False),
        sa.Column(
            "billing_interval", billing_interval, server_default="monthly", nullable=False
        ),
        sa.Column("included_dispatches", sa.Integer(), nullable=False),
        sa.Column("overage_per_dispatch_minor", sa.Integer(), nullable=False),
        sa.Column("max_active_riders", sa.Integer(), nullable=True),
        sa.Column("max_console_seats", sa.Integer(), nullable=True),
        sa.Column("feature_api_access", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("feature_masked_calls", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("feature_whatsapp", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("feature_managed_sms", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "feature_premium_geocoding", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("feature_analytics", sa.Boolean(), server_default="false", nullable=False),
        # Basis points: 2000 = 20%. Ghana charges VAT on non-resident digital
        # services with no registration threshold, B2B included.
        sa.Column("vat_rate_bps", sa.Integer(), server_default="2000", nullable=False),
        # Royalty (15%) or service fee (20%) is genuinely arguable and decides a
        # five-point swing, so it is data set once counsel characterises it.
        sa.Column("wht_rate_bps", sa.Integer(), server_default="1500", nullable=False),
        sa.Column("gross_up", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("usd_reference_minor", sa.Integer(), nullable=True),
        sa.Column("fx_reference_rate", sa.Numeric(12, 6), nullable=True),
        sa.Column("fx_reviewed_at", sa.Date(), nullable=True),
        sa.Column("is_public", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )

    op.create_table(
        "tenants",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        # Becomes the console subdomain, so it is unique and indexed: it is the
        # lookup behind every console request.
        sa.Column("slug", sa.String(63), nullable=False),
        sa.Column("legal_name", sa.String(200), nullable=True),
        sa.Column("country_code", sa.String(2), server_default="GH", nullable=False),
        sa.Column("currency", sa.String(3), server_default="GHS", nullable=False),
        sa.Column("timezone", sa.String(64), server_default="Africa/Accra", nullable=False),
        sa.Column("status", tenant_status, server_default="trial", nullable=False),
        sa.Column(
            "plan_id",
            sa.Uuid(),
            sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("billing_mode", billing_mode, server_default="direct", nullable=False),
        sa.Column("billing_ref", sa.String(120), nullable=True),
        sa.Column("monthly_provider_budget_minor", sa.Integer(), nullable=True),
        sa.Column("logo_url", sa.String(500), nullable=True),
        sa.Column("primary_color", sa.String(9), nullable=True),
        sa.Column("app_display_name", sa.String(60), nullable=True),
        sa.Column("support_phone", sa.String(32), nullable=True),
        sa.Column("sms_sender_id", sa.String(11), nullable=True),
        sa.Column(
            "sms_sender_id_status", sender_id_status, server_default="none", nullable=False
        ),
        sa.Column("sms_sender_id_applied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("courier_licence_ref", sa.String(120), nullable=True),
        sa.Column("licence_expires_at", sa.Date(), nullable=True),
        sa.Column("insurance_ref", sa.String(120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_tenants_slug", "tenants", ["slug"], unique=True)
    op.create_index("ix_tenants_plan_id", "tenants", ["plan_id"])

    # Seeded from the same helpers the test fixtures use, so the two worlds
    # cannot drift into a difference nobody notices.
    op.bulk_insert(sa.table("plans", *(sa.column(c) for c in seed_plans()[0])), seed_plans())
    tenant = seed_default_tenant()
    op.bulk_insert(sa.table("tenants", *(sa.column(c) for c in tenant)), [tenant])


def downgrade() -> None:
    op.drop_index("ix_tenants_plan_id", table_name="tenants")
    op.drop_index("ix_tenants_slug", table_name="tenants")
    op.drop_table("tenants")
    op.drop_table("plans")
    for enum in (
        "sender_id_status",
        "billing_mode",
        "tenant_status",
        "billing_interval",
        "plan_tier",
    ):
        op.execute(sa.text(f"DROP TYPE IF EXISTS {enum}"))
