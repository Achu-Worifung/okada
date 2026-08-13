"""order lines remember which variant was bought

Revision ID: 0032_order_variants
Revises: 0031_catalog_variants
Create Date: 2026-08-12

An order line already snapshots the name and unit price it was bought at, so a
later catalog edit can't rewrite history. Variants add two more things worth
keeping:

* ``variant_id`` — which combination it was, so stock can be put back when the
  order is cancelled, and so "top items" can tell the large jollof from the
  regular. SET NULL: retiring a variant must not delete the orders that bought
  it.
* ``option_values`` — the snapshot of *what* that combination meant ({"Size":
  "M"}). The id alone is not enough: a seller who renames a value would
  otherwise change what a delivered order says it was.

Both are optional. A flat item's line is exactly what it was before.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0032_order_variants"
down_revision: str | Sequence[str] | None = "0031_catalog_variants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "order_items",
        sa.Column(
            "variant_id",
            sa.Uuid(),
            sa.ForeignKey("store_item_variants.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "order_items",
        sa.Column("option_values", sa.JSON(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_column("order_items", "option_values")
    op.drop_column("order_items", "variant_id")
