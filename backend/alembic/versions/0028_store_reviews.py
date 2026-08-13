"""store reviews + denormalized rating aggregates

Revision ID: 0028_store_reviews
Revises: 0027_seller_phone_order_notify
Create Date: 2026-08-12

* ``store_reviews`` — a customer's 1–5 star rating (+ optional comment) of a
  store they ordered from. ``order_id`` ties a review to the delivered order
  that earns it; a unique ``(order_id, store_item_id)`` stops a double-review.
* ``stores.rating_avg`` / ``rating_count`` — denormalized aggregates recomputed
  on each publish, so browse/sort/recommendation reads never aggregate live.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0028_store_reviews"
down_revision: str | Sequence[str] | None = "0027_seller_phone_order_notify"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_review_status_ddl = sa.Enum(
    "pending", "published", "rejected", name="review_status"
)
review_status = postgresql.ENUM(
    "pending", "published", "rejected", name="review_status", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    _review_status_ddl.create(bind, checkfirst=True)

    op.create_table(
        "store_reviews",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "store_item_id",
            sa.Uuid(),
            sa.ForeignKey("store_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("status", review_status, nullable=False, server_default="published"),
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
    op.create_index("ix_store_reviews_store_id", "store_reviews", ["store_id"])
    op.create_index("ix_store_reviews_customer_id", "store_reviews", ["customer_id"])
    op.create_unique_constraint(
        "uq_store_reviews_order_item",
        "store_reviews",
        ["order_id", "store_item_id"],
    )

    op.add_column(
        "stores",
        sa.Column("rating_avg", sa.Float(), nullable=False, server_default="0"),
    )
    op.add_column(
        "stores",
        sa.Column("rating_count", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("stores", "rating_count")
    op.drop_column("stores", "rating_avg")
    op.drop_index("ix_store_reviews_customer_id", table_name="store_reviews")
    op.drop_index("ix_store_reviews_store_id", table_name="store_reviews")
    op.drop_table("store_reviews")
    _review_status_ddl.drop(op.get_bind(), checkfirst=True)
