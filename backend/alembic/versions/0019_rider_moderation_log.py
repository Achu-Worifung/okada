"""append-only rider moderation log (+ merge the two 0018 heads)

Revision ID: 0019_rider_moderation_log
Revises: 0018_terms_acceptance, 0018_rider_disputes_bans
Create Date: 2026-08-06

Two 0018 migrations landed on main independently — ``0018_terms_acceptance`` and
``0018_rider_disputes_bans`` — leaving the history with two heads. This revision
has both as down-revisions, so it also merges them back to a single head.

It adds ``rider_moderation_log``: every ban/unban writes a row, so the platform
keeps a permanent record of who moderated whom, why, and when. The
``users.is_banned`` / ``ban_reason`` columns only hold the latest state, which
unbanning clears; the log is the evidence that a moderation process was
followed. ``user_id`` is SET NULL if the account is deleted, so removing a rider
never takes the history with it.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019_rider_moderation_log"
down_revision: str | Sequence[str] | None = (
    "0018_terms_acceptance",
    "0018_rider_disputes_bans",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rider_moderation_log",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column(
            "actor", sa.String(length=32), nullable=False, server_default="unknown"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_rider_moderation_log_user_id", "rider_moderation_log", ["user_id"]
    )
    # The log is read per-rider, newest first.
    op.create_index(
        "ix_rider_moderation_log_created_at",
        "rider_moderation_log",
        [sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_rider_moderation_log_created_at", table_name="rider_moderation_log")
    op.drop_index("ix_rider_moderation_log_user_id", table_name="rider_moderation_log")
    op.drop_table("rider_moderation_log")
