"""seller + store suspension flags

Revision ID: 0029_seller_store_suspension
Revises: 0028_store_reviews
Create Date: 2026-08-12

Operator moderation of the marketplace: a suspended seller can't sign in or act,
and a suspended store stops appearing to customers and taking orders. Two flags
because they're distinct actions — a store can be pulled without locking its
seller out of the dashboard, and a seller can be suspended without singling out
their store.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0029_seller_store_suspension"
down_revision: str | Sequence[str] | None = "0028_store_reviews"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "seller_accounts",
        sa.Column(
            "is_suspended", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "stores",
        sa.Column(
            "is_suspended", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )


def downgrade() -> None:
    op.drop_column("stores", "is_suspended")
    op.drop_column("seller_accounts", "is_suspended")
