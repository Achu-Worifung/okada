"""delivery rating (sender's post-delivery star rating of the rider)

Revision ID: 0004_delivery_rating
Revises: 0003_device_tokens
Create Date: 2026-07-14

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_delivery_rating"
down_revision: str | None = "0003_device_tokens"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("deliveries", sa.Column("rating", sa.Integer(), nullable=True))
    op.add_column(
        "deliveries", sa.Column("rating_note", sa.String(length=255), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("deliveries", "rating_note")
    op.drop_column("deliveries", "rating")
