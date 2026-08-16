"""stock counting for flat catalog items

Revision ID: 0035_flat_item_stock
Revises: 0034_launch_waitlist
Create Date: 2026-08-15

``store_item_variants.is_default`` — marks the single optionless variant a flat
item materializes when its seller opts into counting stock. Stock lives on the
variant and nowhere else, so an item with no combinations previously had nowhere
to put a number; this flag is what tells that counter apart from a combination a
customer chooses. Existing rows are all real combinations, hence the false
default.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0035_flat_item_stock"
down_revision: str | Sequence[str] | None = "0034_launch_waitlist"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "store_item_variants",
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("store_item_variants", "is_default")
