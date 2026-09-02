"""backfill every operational row onto the founding tenant

Revision ID: 0041_backfill_tenant_id
Revises: 0040_tenant_id_nullable
Create Date: 2026-09-02

Step two of three. Every row that existed before multi-tenancy belongs to the
single fleet this deployment has been running as, seeded in ``0039``.

Batched rather than one statement per table. A single
``UPDATE deliveries SET tenant_id = ...`` takes row locks on the whole table and
holds them for the length of the transaction; on the largest tables here
(``deliveries``, ``delivery_events``, ``notifications``) that is long enough to
block live traffic. Batching keeps each statement short and lets the loop make
progress against a table that is still being written to.

This is the migration that turns a clean-database test green while a real one
fails, so it is worth stating what it must survive: rows inserted *between*
``0040`` and here (they arrive with a NULL ``tenant_id`` and are claimed by the
next batch), and a re-run after an interrupted deploy (the ``WHERE tenant_id IS
NULL`` predicate makes it idempotent).
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.tenancy import DEFAULT_TENANT_ID, LEGACY_TENANT_TABLES

revision: str = "0041_backfill_tenant_id"
down_revision: str | Sequence[str] | None = "0040_tenant_id_nullable"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Rows per statement. Large enough that the round trips do not dominate, small
#: enough that no single statement holds locks long enough to matter.
BATCH_SIZE = 5_000


def upgrade() -> None:
    for table in LEGACY_TENANT_TABLES:
        _backfill(table)


def _backfill(table: str) -> None:
    connection = op.get_bind()
    while True:
        result = connection.execute(
            sa.text(
                f"""
                UPDATE {table} SET tenant_id = :tenant
                WHERE id IN (
                    SELECT id FROM {table} WHERE tenant_id IS NULL LIMIT :batch
                )
                """
            ),
            {"tenant": DEFAULT_TENANT_ID, "batch": BATCH_SIZE},
        )
        if result.rowcount is None or result.rowcount == 0:
            return


def downgrade() -> None:
    """Clearing the column back to NULL is what ``0040``'s downgrade does by
    dropping it, so there is nothing to undo here."""
