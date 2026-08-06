"""dormant-rider waitlisting bookkeeping

Revision ID: 0021_inactive_rider_waitlist
Revises: 0020_document_expiry
Create Date: 2026-08-06

Adds what the nightly dormant-rider sweep needs to move a rider who stopped
coming online onto the waitlist — freeing their region spot for an active rider,
without banning them:

* ``riders.last_online_at`` — the last time a rider was known to be online
  (refreshed on go-online / go-offline / presence-reap; never on every
  heartbeat). NULL until first online, where the sweep counts from sign-up. It is
  the "last seen working" clock inactivity is measured against — not live
  presence, which stays in Redis.
* ``riders.waitlisted`` / ``riders.waitlisted_at`` — whether the rider is on the
  waitlist (moved off their region spot, blocked from going online until they
  re-join a region) and when they were moved there. Server default false, so
  every existing rider upgrades as not waitlisted.
* ``riders.waitlisted_region_id`` — the region the rider held when waitlisted,
  remembered so a returning rider is offered their old spot back (SET NULL if
  that region is retired). Cleared once they're back in a region.
* ``platform_settings.inactive_rider_max_days`` — the operator-tunable window; a
  rider dormant longer than this is waitlisted. Server default 30 matches the
  config default, so the existing settings row upgrades in place. 0 disables.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021_inactive_rider_waitlist"
down_revision: str | None = "0020_document_expiry"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "riders",
        sa.Column("last_online_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "riders",
        sa.Column(
            "waitlisted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "riders",
        sa.Column("waitlisted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "riders",
        sa.Column(
            "waitlisted_region_id",
            sa.Uuid(),
            sa.ForeignKey("regions.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    op.drop_column("riders", "waitlisted_region_id")
    op.drop_column("riders", "waitlisted_at")
    op.drop_column("riders", "waitlisted")
    op.drop_column("riders", "last_online_at")
