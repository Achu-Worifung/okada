"""deliveries.order_group_id (link split multi-drop siblings)

Revision ID: 0005_delivery_order_group
Revises: 0004_delivery_stops
Create Date: 2026-07-20

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_delivery_order_group"
down_revision: str | None = "0004_delivery_stops"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "deliveries", sa.Column("order_group_id", sa.Uuid(), nullable=True)
    )
    op.create_index(
        "ix_deliveries_order_group_id", "deliveries", ["order_group_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_deliveries_order_group_id", table_name="deliveries")
    op.drop_column("deliveries", "order_group_id")
