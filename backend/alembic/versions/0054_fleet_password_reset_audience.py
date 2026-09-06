"""add 'fleet_password_reset' to email_audience

Revision ID: 0054_fleet_password_reset_audience
Revises: 0053_billing_enum_types
Create Date: 2026-09-06

"""
from collections.abc import Sequence

from alembic import op

revision: str = "0054_fleet_password_reset_audience"
down_revision: str | None = "0053_billing_enum_types"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside the migration's transaction block.
    with op.get_context().autocommit_block():
        op.execute(
            "ALTER TYPE email_audience ADD VALUE IF NOT EXISTS 'fleet_password_reset'"
        )


def downgrade() -> None:
    # PostgreSQL cannot drop a single enum value; leaving it in place is safe.
    pass
