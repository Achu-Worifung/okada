"""broadcast log with idempotency keys

Revision ID: 0016_announcement_log
Revises: 0015_regions_hourly_onboarding
Create Date: 2026-08-03

Adds ``announcements`` — the record of every operator-authored broadcast.

A broadcast fans out into N rows of ``notifications`` and cannot be recalled,
so without a log the only answer to "did that send?" after a dropped response
is to retry, which double-pushes the whole platform. ``idempotency_key`` closes
that: the client mints one per composed message, and a replay returns the
original row instead of fanning out again.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_announcement_log"
down_revision: str | None = "0015_regions_hourly_onboarding"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "announcements",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("body", sa.String(length=255), nullable=False),
        sa.Column("target", sa.String(length=16), nullable=False),
        sa.Column(
            "region_id",
            sa.Uuid(),
            sa.ForeignKey("regions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "recipient_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column("idempotency_key", sa.String(length=64), nullable=True),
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
    # Unique so a concurrent double-submit collides at the database rather than
    # racing past an application-level check and sending twice.
    op.create_index(
        "ix_announcements_idempotency_key",
        "announcements",
        ["idempotency_key"],
        unique=True,
    )
    # The log is always read newest-first.
    op.create_index(
        "ix_announcements_created_at", "announcements", [sa.text("created_at DESC")]
    )


def downgrade() -> None:
    op.drop_index("ix_announcements_created_at", table_name="announcements")
    op.drop_index("ix_announcements_idempotency_key", table_name="announcements")
    op.drop_table("announcements")
