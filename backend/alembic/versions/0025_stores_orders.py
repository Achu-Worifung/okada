"""marketplace: seller accounts, stores, catalog, orders + payment generalization

Revision ID: 0025_stores_orders
Revises: 0024_dispute_escrow
Create Date: 2026-08-10

Adds the commerce layer on top of the delivery platform:

* ``seller_accounts`` — email+password portal logins (like ``developer_accounts``),
  each owning one store via a service-account ``User``.
* ``stores`` + ``store_items`` — the store profile (with a pickup location an
  order's delivery is dispatched from) and its catalog.
* ``orders`` + ``order_items`` + ``order_events`` — the order aggregate. Once a
  seller marks an order ready it spawns a delivery (``orders.delivery_id``) that
  carries it through the existing dispatch pipeline.

It also generalizes ``payments`` so a payment can be against a delivery *or* an
order: ``payments.delivery_id`` becomes nullable and a nullable ``order_id`` is
added, keeping one payments table for both flows (the provider reference is
whichever id is set, so the webhook reconciles them the same way).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0025_stores_orders"
down_revision: str | Sequence[str] | None = "0024_dispute_escrow"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The new order lifecycle type. Created explicitly below, then referenced by the
# columns with create_type=False so create_table doesn't try to recreate it.
_order_status_ddl = sa.Enum(
    "placed",
    "accepted",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
    name="order_status",
)
order_status = postgresql.ENUM(
    "placed",
    "accepted",
    "preparing",
    "ready",
    "out_for_delivery",
    "delivered",
    "cancelled",
    name="order_status",
    create_type=False,
)

# Existing types (created in 0001 / 0024), reused here — never recreated.
payment_method = postgresql.ENUM(
    "cash", "paystack", name="payment_method", create_type=False
)
payment_status = postgresql.ENUM(
    "pending", "paid", "failed", "refunded", name="payment_status", create_type=False
)


def _timestamps() -> list[sa.Column]:
    return [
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
    ]


def upgrade() -> None:
    bind = op.get_bind()
    _order_status_ddl.create(bind, checkfirst=True)

    # --- seller accounts --------------------------------------------------
    op.create_table(
        "seller_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
    )
    op.create_index(
        "ix_seller_accounts_email", "seller_accounts", ["email"], unique=True
    )
    op.create_index("ix_seller_accounts_user_id", "seller_accounts", ["user_id"])

    # --- stores + catalog -------------------------------------------------
    op.create_table(
        "stores",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "seller_id",
            sa.Uuid(),
            sa.ForeignKey("seller_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("logo_path", sa.String(length=255), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("lng", sa.Float(), nullable=True),
        sa.Column(
            "region_id",
            sa.Uuid(),
            sa.ForeignKey("regions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
    )
    op.create_index("ix_stores_seller_id", "stores", ["seller_id"], unique=True)
    op.create_index("ix_stores_region_id", "stores", ["region_id"])

    op.create_table(
        "store_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("price", sa.Float(), nullable=False),
        sa.Column("photo_path", sa.String(length=255), nullable=True),
        sa.Column(
            "is_available", sa.Boolean(), nullable=False, server_default=sa.true()
        ),
        *_timestamps(),
    )
    op.create_index("ix_store_items_store_id", "store_items", ["store_id"])

    # --- orders -----------------------------------------------------------
    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "customer_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("store_name", sa.String(length=120), nullable=False),
        sa.Column("status", order_status, nullable=False, server_default="placed"),
        sa.Column("item_subtotal", sa.Float(), nullable=False),
        sa.Column("delivery_fare", sa.Float(), nullable=False),
        sa.Column("total", sa.Float(), nullable=False),
        sa.Column("payment_method", payment_method, nullable=False),
        sa.Column(
            "payment_status", payment_status, nullable=False, server_default="pending"
        ),
        sa.Column("dropoff_address", sa.String(length=255), nullable=False),
        sa.Column("dropoff_lat", sa.Float(), nullable=False),
        sa.Column("dropoff_lng", sa.Float(), nullable=False),
        sa.Column("recipient_name", sa.String(length=120), nullable=False),
        sa.Column("recipient_phone", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="SET NULL"),
            nullable=True,
        ),
        *_timestamps(),
    )
    op.create_index("ix_orders_customer_id", "orders", ["customer_id"])
    op.create_index("ix_orders_store_id", "orders", ["store_id"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_delivery_id", "orders", ["delivery_id"])

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "store_item_id",
            sa.Uuid(),
            sa.ForeignKey("store_items.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])

    op.create_table(
        "order_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", order_status, nullable=False),
        sa.Column("note", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_order_events_order_id", "order_events", ["order_id"])

    # --- generalize payments to serve orders too --------------------------
    op.alter_column(
        "payments", "delivery_id", existing_type=sa.Uuid(), nullable=True
    )
    op.add_column(
        "payments",
        sa.Column(
            "order_id",
            sa.Uuid(),
            sa.ForeignKey("orders.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_payments_order_id", "payments", ["order_id"])


def downgrade() -> None:
    op.drop_index("ix_payments_order_id", table_name="payments")
    op.drop_column("payments", "order_id")
    op.alter_column(
        "payments", "delivery_id", existing_type=sa.Uuid(), nullable=False
    )

    op.drop_table("order_events")
    op.drop_table("order_items")
    op.drop_table("orders")
    op.drop_table("store_items")
    op.drop_table("stores")
    op.drop_table("seller_accounts")

    _order_status_ddl.drop(op.get_bind(), checkfirst=True)
