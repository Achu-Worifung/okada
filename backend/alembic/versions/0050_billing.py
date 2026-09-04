"""invoices, the money that settles them, and Ghana's three tax lines

Revision ID: 0050_billing
Revises: 0049_provider_metering
Create Date: 2026-09-03

Two tables and one correction.

The tables separate **what is owed** from **how it arrived**, which is the
schema-level answer to risk B1. Ghanaian banks disable international online card
payments by default and the setting resets, so a schema that assumes a card — or
any payment service provider at all — is a schema that cannot be paid. Here the
rail is a column, bank transfer is the default, and there is no PSP object
anywhere on the critical path.

The correction is to ``plans``. It carried a single ``vat_rate_bps`` of 2000,
which is the right *total* but the wrong shape: Ghana's VAT Act 2025, in force
since 1 January 2026, is VAT 15% + NHIL 2.5% + GETFund 2.5% — three separate
charges on one base, now that the reform removed cascading and repealed the 1%
COVID levy. It also made NHIL and GETFund reclaimable as input tax for the first
time, so a customer handed one blended "VAT 20%" line cannot reclaim the 5%.
Splitting the column is what lets an invoice print three lines their accountant
can actually use.

The split is value-preserving: 1500 + 250 + 250 = the 2000 that was there.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0050_billing"
down_revision: str | Sequence[str] | None = "0049_provider_metering"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Identical to every other policy in this chain. One that drifted from its
# neighbours would be the one nobody notices is wrong.
_TENANT_GUC = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"

_TABLES = ("invoices", "payments_received")


def upgrade() -> None:
    # --- the tax split ----------------------------------------------------
    op.alter_column(
        "plans", "vat_rate_bps", server_default="1500", existing_type=sa.Integer()
    )
    op.add_column(
        "plans",
        sa.Column("nhil_rate_bps", sa.Integer(), nullable=False, server_default="250"),
    )
    op.add_column(
        "plans",
        sa.Column(
            "getfund_rate_bps", sa.Integer(), nullable=False, server_default="250"
        ),
    )
    # Existing rows carry the blended 2000. Rewriting them to the components
    # keeps the effective rate identical while making it itemisable.
    op.execute(sa.text("UPDATE plans SET vat_rate_bps = 1500 WHERE vat_rate_bps = 2000"))

    # --- invoices ---------------------------------------------------------
    op.create_table(
        "invoices",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("number", sa.String(30), nullable=True),
        sa.Column(
            "plan_id", sa.Uuid(), sa.ForeignKey("plans.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="GHS"),
        sa.Column("subscription_minor", sa.Integer(), nullable=False),
        sa.Column("overage_minor", sa.Integer(), nullable=False),
        sa.Column("pass_through_minor", sa.Integer(), nullable=False),
        sa.Column("subtotal_minor", sa.Integer(), nullable=False),
        sa.Column("vat_minor", sa.Integer(), nullable=False),
        sa.Column("nhil_minor", sa.Integer(), nullable=False),
        sa.Column("getfund_minor", sa.Integer(), nullable=False),
        sa.Column("vat_rate_bps", sa.Integer(), nullable=False),
        sa.Column("nhil_rate_bps", sa.Integer(), nullable=False),
        sa.Column("getfund_rate_bps", sa.Integer(), nullable=False),
        sa.Column("total_minor", sa.Integer(), nullable=False),
        sa.Column("wht_rate_bps", sa.Integer(), nullable=False),
        sa.Column(
            "grossed_up", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("usd_equivalent_minor", sa.Integer(), nullable=True),
        sa.Column("fx_rate_used", sa.Numeric(12, 6), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("evat_reference", sa.String(64), nullable=True),
        sa.Column("external_ref", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tenant_id", "number", name="uq_invoices_tenant_number"),
        # One invoice per fleet per period: the guard that stops a retried
        # nightly job billing a month twice.
        sa.UniqueConstraint(
            "tenant_id", "period_start", name="uq_invoices_tenant_period"
        ),
    )
    op.create_index("ix_invoices_tenant_id", "invoices", ["tenant_id"])
    op.create_index("ix_invoices_tenant_status", "invoices", ["tenant_id", "status"])

    # --- payments ---------------------------------------------------------
    op.create_table(
        "payments_received",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("amount_minor", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="GHS"),
        sa.Column("rail", sa.String(20), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reference", sa.String(120), nullable=True),
        sa.Column(
            "wht_amount_minor", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("wht_certificate_ref", sa.String(120), nullable=True),
        sa.Column(
            "recorded_by", sa.String(64), nullable=False, server_default="unknown"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_payments_received_tenant_id", "payments_received", ["tenant_id"]
    )
    op.create_index(
        "ix_payments_received_invoice_id", "payments_received", ["invoice_id"]
    )
    op.create_index(
        "ix_payments_received_invoice", "payments_received", ["tenant_id", "invoice_id"]
    )

    # --- the claim marker on metered usage --------------------------------
    op.add_column(
        "usage_events",
        sa.Column(
            "invoice_id",
            sa.Uuid(),
            sa.ForeignKey("invoices.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_usage_events_invoice_id", "usage_events", ["invoice_id"])

    if op.get_bind().dialect.name != "postgresql":
        return
    for table in _TABLES:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        # FORCE, so the owner does not bypass its own policy — Alembic and the
        # app may both connect as the owner, and without this the guarantee is
        # decorative.
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""
                CREATE POLICY tenant_isolation ON {table}
                USING (tenant_id = {_TENANT_GUC})
                WITH CHECK (tenant_id = {_TENANT_GUC})
                """
            )
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        for table in _TABLES:
            op.execute(sa.text(f"DROP POLICY IF EXISTS tenant_isolation ON {table}"))

    op.drop_index("ix_usage_events_invoice_id", table_name="usage_events")
    op.drop_column("usage_events", "invoice_id")

    for index in (
        "ix_payments_received_invoice",
        "ix_payments_received_invoice_id",
        "ix_payments_received_tenant_id",
    ):
        op.drop_index(index, table_name="payments_received")
    op.drop_table("payments_received")

    op.drop_index("ix_invoices_tenant_status", table_name="invoices")
    op.drop_index("ix_invoices_tenant_id", table_name="invoices")
    op.drop_table("invoices")

    op.execute(sa.text("UPDATE plans SET vat_rate_bps = 2000 WHERE vat_rate_bps = 1500"))
    op.drop_column("plans", "getfund_rate_bps")
    op.drop_column("plans", "nhil_rate_bps")
    op.alter_column(
        "plans", "vat_rate_bps", server_default="2000", existing_type=sa.Integer()
    )
