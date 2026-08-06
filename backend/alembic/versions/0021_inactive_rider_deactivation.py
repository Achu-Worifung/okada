"""dormant-rider deactivation bookkeeping

Revision ID: 0021_inactive_rider_deactivation
Revises: 0020_document_expiry
Create Date: 2026-08-06

Adds the two pieces the nightly dormant-rider sweep needs:

* ``riders.last_online_at`` — the last time a rider was known to be online
  (refreshed when they go online, drop offline, or are reaped offline; never on
  every heartbeat). NULL for a rider who has never come online, where the sweep
  counts from sign-up instead. It is the "last seen working" clock inactivity is
  measured against — not live presence, which stays in Redis.
* ``platform_settings.inactive_rider_max_days`` — the operator-tunable window; a
  rider dormant longer than this is auto-deactivated. Server default 30 matches
  the config default, so the existing settings row upgrades in place. 0 disables.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_inactive_rider_deactivation"
down_revision: str | None = "0020_document_expiry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "riders",
        sa.Column("last_online_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "platform_settings",
        sa.Column(
            "inactive_rider_max_days",
            sa.Integer(),
            nullable=False,
            server_default="30",
        ),
    )


def downgrade() -> None:
    op.drop_column("platform_settings", "inactive_rider_max_days")
    op.drop_column("riders", "last_online_at")
