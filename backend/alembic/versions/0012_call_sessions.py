"""call_sessions + call_events (in-trip masked calling)

Revision ID: 0012_call_sessions
Revises: 0011_stop_verification
Create Date: 2026-07-28

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_call_sessions"
down_revision: str | None = "0011_stop_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "call_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "delivery_id",
            sa.Uuid(),
            sa.ForeignKey("deliveries.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "stop_id",
            sa.Uuid(),
            sa.ForeignKey("delivery_stops.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("provider_session_id", sa.String(length=64), nullable=False),
        sa.Column("party_a_role", sa.String(length=16), nullable=False),
        sa.Column("party_a_phone", sa.String(length=20), nullable=False),
        sa.Column("party_a_proxy", sa.String(length=20), nullable=False),
        sa.Column("party_b_role", sa.String(length=16), nullable=False),
        sa.Column("party_b_phone", sa.String(length=20), nullable=False),
        sa.Column("party_b_proxy", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False, server_default="active"),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_call_sessions_delivery_id", "call_sessions", ["delivery_id"])
    op.create_index(
        "ix_call_sessions_provider_session_id",
        "call_sessions",
        ["provider_session_id"],
    )

    op.create_table(
        "call_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "call_session_id",
            sa.Uuid(),
            sa.ForeignKey("call_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("provider_call_id", sa.String(length=64), nullable=True),
        sa.Column("from_role", sa.String(length=16), nullable=True),
        sa.Column("to_role", sa.String(length=16), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_call_events_call_session_id", "call_events", ["call_session_id"])


def downgrade() -> None:
    op.drop_table("call_events")
    op.drop_table("call_sessions")
