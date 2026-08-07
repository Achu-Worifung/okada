"""operator-tunable rider availability (offer-eligibility) window

Revision ID: 0023_rider_available_ttl
Revises: 0022_dispute_enums, 0022_pricing_quote_ttl
Create Date: 2026-08-07

Two 0022 migrations landed independently — ``0022_dispute_enums`` and
``0022_pricing_quote_ttl`` — leaving the history with two heads. This revision
has both as down-revisions, so it also merges them back to a single head.

It adds ``platform_settings.rider_available_ttl_s``: how long a rider stays
offer-eligible after their last heartbeat. It outlives the live presence TTL, so
a rider who backgrounds the app keeps receiving offer pushes for a grace window
instead of dropping offline within seconds. The server default matches the
config default (180s), so the existing row upgrades in place and a deployment
that never touches the console behaves exactly as before.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023_rider_available_ttl"
down_revision: str | Sequence[str] | None = (
    "0022_dispute_enums",
    "0022_pricing_quote_ttl",
)
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "platform_settings",
        sa.Column(
            "rider_available_ttl_s",
            sa.Integer(),
            nullable=False,
            server_default="180",
        ),
    )


def downgrade() -> None:
    op.drop_column("platform_settings", "rider_available_ttl_s")
