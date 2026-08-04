"""rider disputes + rider bans

Revision ID: 0018_rider_disputes_bans
Revises: 0017_platform_settings_expansion
Create Date: 2026-08-04

Adds two moderation capabilities:

* ``rider_disputes`` — a sender's formal complaint about the rider who handled
  one of their deliveries, triaged by an operator in the admin console.
* Ban columns on ``users`` — an operator can ban a rider from working; a banned
  rider can't go online or accept offers, so they never receive new jobs.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_rider_disputes_bans"
down_revision: str | None = "0017_platform_settings_expansion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # --- Rider bans (moderation flag on the user) -------------------------
    op.add_column(
        "users",
        sa.Column(
            "is_banned", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.add_column(
        "users", sa.Column("ban_reason", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "users",
        sa.Column("banned_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- Rider disputes ---------------------------------------------------
    op.create_table(
        "rider_disputes",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sender_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rider_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column(
            "status", sa.String(length=16), nullable=False, server_default="open"
        ),
        sa.Column("resolution_note", sa.String(length=500), nullable=True),
        sa.Column("resolved_by", sa.String(length=16), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_rider_disputes_delivery_id", "rider_disputes", ["delivery_id"]
    )
    op.create_index("ix_rider_disputes_sender_id", "rider_disputes", ["sender_id"])
    op.create_index("ix_rider_disputes_rider_id", "rider_disputes", ["rider_id"])
    op.create_index("ix_rider_disputes_status", "rider_disputes", ["status"])


def downgrade() -> None:
    op.drop_index("ix_rider_disputes_status", table_name="rider_disputes")
    op.drop_index("ix_rider_disputes_rider_id", table_name="rider_disputes")
    op.drop_index("ix_rider_disputes_sender_id", table_name="rider_disputes")
    op.drop_index("ix_rider_disputes_delivery_id", table_name="rider_disputes")
    op.drop_table("rider_disputes")

    op.drop_column("users", "banned_at")
    op.drop_column("users", "ban_reason")
    op.drop_column("users", "is_banned")
