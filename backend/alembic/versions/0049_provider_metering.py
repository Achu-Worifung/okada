"""what our providers cost us, and the addresses we stop paying to look up

Revision ID: 0049_provider_metering
Revises: 0048_provider_credentials
Create Date: 2026-09-03

Two tables, both born tenant-scoped with their policies — the ``0046`` pattern,
where a table created after tenancy exists never needs the nullable / backfill /
constrain sequence.

``usage_events`` is why risk C1 will not happen twice. The cost of a delivery
used to be spread across a Twilio bill, a Google bill and an assumption, and the
assumption was wrong by a factor of six. A margin nobody is counting is a margin
you learn about from an invoice.

``geocode_cache`` is the largest cost lever in the slice and the least
interesting to look at. A courier delivers to the same pharmacy and the same
estate gate week after week; without this we pay to resolve each one every time.
Its row-level-security policy is a confidentiality property as much as a
correctness one — the set of addresses a fleet delivers to is its customer list,
and a rival must not be able to probe for it.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0049_provider_metering"
down_revision: str | Sequence[str] | None = "0048_provider_credentials"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Identical to 0043's and 0046's. A policy that drifted from the others would be
# the one nobody notices is wrong.
_TENANT_GUC = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"

_TABLES = ("usage_events", "geocode_cache")


def upgrade() -> None:
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("provider_cost_minor", sa.Integer(), nullable=False),
        sa.Column("external_event_id", sa.String(200), nullable=False),
        sa.Column(
            "provider", sa.String(30), nullable=False, server_default=""
        ),
        sa.UniqueConstraint(
            "tenant_id", "external_event_id", name="uq_usage_events_external"
        ),
    )
    op.create_index("ix_usage_events_tenant_id", "usage_events", ["tenant_id"])
    op.create_index("ix_usage_events_delivery_id", "usage_events", ["delivery_id"])
    op.create_index("ix_usage_events_occurred_at", "usage_events", ["occurred_at"])
    op.create_index(
        "ix_usage_events_tenant_occurred", "usage_events", ["tenant_id", "occurred_at"]
    )

    op.create_table(
        "geocode_cache",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("query_hash", sa.String(64), nullable=False),
        sa.Column("query", sa.String(255), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lng", sa.Float(), nullable=False),
        sa.Column("formatted_address", sa.String(255), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("hits", sa.Integer(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "tenant_id", "query_hash", name="uq_geocode_cache_query"
        ),
    )
    op.create_index("ix_geocode_cache_tenant_id", "geocode_cache", ["tenant_id"])

    if op.get_bind().dialect.name != "postgresql":
        return
    for table in _TABLES:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        # FORCE, so the owner does not bypass its own policy — Alembic and quite
        # possibly the app connect as the owner, and without this the guarantee
        # is decorative.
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
    op.drop_index("ix_geocode_cache_tenant_id", table_name="geocode_cache")
    op.drop_table("geocode_cache")
    for index in (
        "ix_usage_events_tenant_occurred",
        "ix_usage_events_occurred_at",
        "ix_usage_events_delivery_id",
        "ix_usage_events_tenant_id",
    ):
        op.drop_index(index, table_name="usage_events")
    op.drop_table("usage_events")
