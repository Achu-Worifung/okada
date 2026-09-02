"""platform_settings becomes tenant_settings

Revision ID: 0044_tenant_settings
Revises: 0043_rls
Create Date: 2026-09-02

A rename that finishes a change already made in code. ``platform_settings`` was
one row under a fixed id, back when there was one operator; ``0042`` gave it a
``tenant_id`` and the repository stopped reading by that fixed key, because with
a second fleet the lookup found nothing and the insert collided. The table name
was the last thing still claiming it was global.

``UNIQUE (tenant_id)`` is the part that is not cosmetic. The repository reads
this row with ``LIMIT 1`` scoped to the tenant, so two rows for one fleet would
mean an arbitrary rate card — one price on one request, another on the next,
with nothing erroring. That is the shape of risk D7: wrong money, discovered by
a customer. The constraint makes a second row impossible rather than unlikely.

Renaming carries indexes, constraints and row-level-security policies along with
the table, so ``0043``'s isolation survives untouched — asserted by
``test_rls_postgres.py``, which reads the policies back under the new names.
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0044_tenant_settings"
down_revision: str | Sequence[str] | None = "0043_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.rename_table("platform_settings", "tenant_settings")
    op.rename_table("platform_settings_audit", "tenant_settings_audit")

    # The indexes 0040 created are named after the old tables; leaving them
    # would mean an index called ix_platform_settings_tenant_id on a table
    # called tenant_settings, which is the kind of thing that wastes an hour
    # during an incident.
    op.execute(
        "ALTER INDEX ix_platform_settings_tenant_id "
        "RENAME TO ix_tenant_settings_tenant_id"
    )
    op.execute(
        "ALTER INDEX ix_platform_settings_audit_tenant_id "
        "RENAME TO ix_tenant_settings_audit_tenant_id"
    )
    op.execute(
        "ALTER TABLE tenant_settings "
        "RENAME CONSTRAINT fk_platform_settings_tenant_id "
        "TO fk_tenant_settings_tenant_id"
    )
    op.execute(
        "ALTER TABLE tenant_settings_audit "
        "RENAME CONSTRAINT fk_platform_settings_audit_tenant_id "
        "TO fk_tenant_settings_audit_tenant_id"
    )

    op.create_unique_constraint(
        "uq_tenant_settings_tenant", "tenant_settings", ["tenant_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_tenant_settings_tenant", "tenant_settings", type_="unique")
    op.execute(
        "ALTER TABLE tenant_settings_audit "
        "RENAME CONSTRAINT fk_tenant_settings_audit_tenant_id "
        "TO fk_platform_settings_audit_tenant_id"
    )
    op.execute(
        "ALTER TABLE tenant_settings "
        "RENAME CONSTRAINT fk_tenant_settings_tenant_id "
        "TO fk_platform_settings_tenant_id"
    )
    op.execute(
        "ALTER INDEX ix_tenant_settings_audit_tenant_id "
        "RENAME TO ix_platform_settings_audit_tenant_id"
    )
    op.execute(
        "ALTER INDEX ix_tenant_settings_tenant_id "
        "RENAME TO ix_platform_settings_tenant_id"
    )
    op.rename_table("tenant_settings_audit", "platform_settings_audit")
    op.rename_table("tenant_settings", "platform_settings")
