"""stores keep opening hours and close themselves

Revision ID: 0033_store_hours
Revises: 0032_order_variants
Create Date: 2026-08-13

A seller had to press "open" every morning and "close" every night, and the
night they forgot, the store took orders nobody was there to cook. This adds
the schedule that does it for them:

* ``store_hours`` — the weekly opening windows, as minutes since midnight on a
  weekday (0 = Monday). Several rows per day are allowed (lunch and dinner),
  and a night that runs past midnight is stored as two rows either side of it,
  so "open now?" stays one indexed comparison.
* ``stores.hours_enabled`` — whether that schedule decides. Off by default, so
  every existing store keeps behaving exactly as it did: open whenever
  ``is_open`` says so.
* ``stores.closed_until`` — a pause that expires by itself ("sold out, back
  tomorrow"), so a seller cannot forget to undo it.

``is_open`` survives unchanged as the master switch; openness is derived, never
written by a job, so there is no state here that can drift out of date.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0033_store_hours"
down_revision: str | Sequence[str] | None = "0032_order_variants"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "stores",
        sa.Column(
            "hours_enabled", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "stores",
        sa.Column("closed_until", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "store_hours",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "store_id",
            sa.Uuid(),
            sa.ForeignKey("stores.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("weekday", sa.Integer(), nullable=False),
        # Minutes since midnight; closes_at may be 1440, the midnight that ends
        # the day.
        sa.Column("opens_at", sa.Integer(), nullable=False),
        sa.Column("closes_at", sa.Integer(), nullable=False),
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
    # Browse asks "which stores are open at this minute today?" on every page,
    # which is a lookup by (store, weekday) into this table.
    op.create_index(
        "ix_store_hours_store_weekday", "store_hours", ["store_id", "weekday"]
    )


def downgrade() -> None:
    op.drop_index("ix_store_hours_store_weekday", table_name="store_hours")
    op.drop_table("store_hours")
    op.drop_column("stores", "closed_until")
    op.drop_column("stores", "hours_enabled")
