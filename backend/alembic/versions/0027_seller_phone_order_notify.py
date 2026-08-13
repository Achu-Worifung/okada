"""seller phone + order-scoped inbox notifications

Revision ID: 0027_seller_phone_order_notify
Revises: 0026_store_images_categories
Create Date: 2026-08-12

* ``seller_accounts.phone`` — an optional SMS number so a seller can be texted
  when a new order lands (they run a web dashboard and have no push tokens).
* ``notifications.order_id`` — lets an inbox entry point at an order, so an
  order-status notification deep-links to the shop order screen the way a
  delivery notification points at a delivery.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0027_seller_phone_order_notify"
down_revision: str | Sequence[str] | None = "0026_store_images_categories"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "seller_accounts", sa.Column("phone", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "notifications",
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("notifications", "order_id")
    op.drop_column("seller_accounts", "phone")
