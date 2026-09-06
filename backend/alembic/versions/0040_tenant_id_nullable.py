"""tenant_id on every operational table (nullable)

Revision ID: 0040_tenant_id_nullable
Revises: 0039_tenants
Create Date: 2026-09-02

Step one of three, and the split is the point.

Adding ``tenant_id NOT NULL`` to twenty-four tables in a single migration takes
an ``ACCESS EXCLUSIVE`` lock on each while PostgreSQL rewrites it, and a live
database notices. So the column arrives nullable and unconstrained here (cheap:
a nullable column with no default is a catalogue change, not a rewrite),
``0041`` backfills it in batches, and only ``0042`` adds ``NOT NULL`` and the
foreign keys — by which point every row already satisfies them.

The index is created here rather than in ``0042`` for the same reason: it is
needed before the backfill's ``WHERE tenant_id IS NULL`` scans, and building it
on a mostly-empty column is cheaper than building it afterwards.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.tenancy import LEGACY_TENANT_TABLES

revision: str = "0040_tenant_id_nullable"
down_revision: str | Sequence[str] | None = "0039_tenants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    for table in LEGACY_TENANT_TABLES:
        op.add_column(table, sa.Column("tenant_id", sa.Uuid(), nullable=True))
        op.create_index(f"ix_{table}_tenant_id", table, ["tenant_id"])


def downgrade() -> None:
    for table in LEGACY_TENANT_TABLES:
        op.drop_index(f"ix_{table}_tenant_id", table_name=table)
        op.drop_column(table, "tenant_id")
