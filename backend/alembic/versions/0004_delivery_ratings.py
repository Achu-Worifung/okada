"""delivery_ratings table (sender rates the rider)

Revision ID: 0004_delivery_ratings
Revises: 0003_device_tokens
Create Date: 2026-07-20

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_delivery_ratings"
down_revision: str | None = "0003_device_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "delivery_ratings",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "rider_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("stars", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(length=500), nullable=True),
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
    op.create_index("ix_delivery_ratings_delivery_id", "delivery_ratings", ["delivery_id"])
    op.create_index("ix_delivery_ratings_rider_id", "delivery_ratings", ["rider_id"])


def downgrade() -> None:
    op.drop_table("delivery_ratings")
