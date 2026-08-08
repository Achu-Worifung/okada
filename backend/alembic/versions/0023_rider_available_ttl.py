"""operator-tunable rider availability (offer-eligibility) window

Revision ID: 0023_rider_available_ttl
Revises: 0023_merge_0022_heads
Create Date: 2026-08-07

This revision originally took both 0022 heads (``0022_dispute_enums`` and
``0022_pricing_quote_ttl``) as its down-revisions, merging them itself. Master
had meanwhile grown ``0023_merge_0022_heads``, which merges the very same pair.
Merging the two branches therefore re-created the two-head failure one level up
— a merge revision is only a fix if exactly one of them exists. This now sits
*after* that merge, so the graph is linear again.

The lesson is the one ``0023_merge_0022_heads`` already records: before adding a
migration on a long-lived branch, rebase on master and re-parent onto whatever
head is actually there. Do not merge heads inline in a migration that also
carries a schema change — the merge cannot then be dropped without losing the
schema change too.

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
down_revision: str | Sequence[str] | None = "0023_merge_0022_heads"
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
