"""add 'expired' to delivery_status (no rider found)

Revision ID: 0002_delivery_status_expired
Revises: 0001_initial
Create Date: 2026-07-03

"""
from collections.abc import Sequence

from alembic import op

revision: str = "0002_delivery_status_expired"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside the migration's transaction block.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE delivery_status ADD VALUE IF NOT EXISTS 'expired'")


def downgrade() -> None:
    # PostgreSQL cannot drop a single enum value; leaving 'expired' in place is safe.
    pass
