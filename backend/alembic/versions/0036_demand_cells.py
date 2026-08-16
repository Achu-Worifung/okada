"""demand cells — booking history aggregated for the rider heatmap

Revision ID: 0036_demand_cells
Revises: 0035_flat_item_stock
Create Date: 2026-08-16

``demand_cells`` holds one row per geohash cell per hour-of-week: how many
deliveries were booked from there, how many found no rider, and a
recency-weighted score normalised within the slot. Entirely derived from
``deliveries`` by the nightly ``demand.rebuild_demand_cells`` task, so it starts
empty and can be dropped and regenerated at any time.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0036_demand_cells"
down_revision: str | Sequence[str] | None = "0035_flat_item_stock"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "demand_cells",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("geohash", sa.String(length=12), nullable=False),
        sa.Column("day_of_week", sa.Integer(), nullable=False),
        sa.Column("hour", sa.Integer(), nullable=False),
        sa.Column("sample_count", sa.Integer(), nullable=False),
        sa.Column("unmet_count", sa.Integer(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("avg_fare", sa.Float(), nullable=False),
        sa.Column("center_lat", sa.Float(), nullable=False),
        sa.Column("center_lng", sa.Float(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "geohash", "day_of_week", "hour", name="uq_demand_cells_cell_slot"
        ),
    )
    # Every read filters on the slot first, then narrows by position.
    op.create_index(
        "ix_demand_cells_slot", "demand_cells", ["day_of_week", "hour"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_demand_cells_slot", table_name="demand_cells")
    op.drop_table("demand_cells")
