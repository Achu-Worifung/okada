"""operator-tunable quote-lock window

Revision ID: 0022_pricing_quote_ttl
Revises: 0021_inactive_rider_waitlist
Create Date: 2026-08-06

Adds ``pricing_quote_ttl_seconds`` to ``platform_settings`` so the window a
quoted price is held for is tuned from the admin console, alongside the rate card
it protects — rather than living in ``.env`` and needing a redeploy. The server
default matches the config default, so the existing row upgrades in place and a
deployment that never touches the console is unchanged.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022_pricing_quote_ttl"
down_revision: str | None = "0021_inactive_rider_waitlist"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "platform_settings",
        sa.Column(
            "pricing_quote_ttl_seconds",
            sa.Integer(),
            nullable=False,
            server_default="900",
        ),
    )


def downgrade() -> None:
    op.drop_column("platform_settings", "pricing_quote_ttl_seconds")
