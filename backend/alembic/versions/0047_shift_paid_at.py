"""mark a rider's shifts as paid — the fleet's own reconciliation

Revision ID: 0047_shift_paid_at
Revises: 0046_fleet_sessions
Create Date: 2026-09-03

``payouts`` was deleted in ``0038``: paying riders out of our Paystack balance
was the single most licence-triggering thing in the repo, and under the pivot the
fleet employs its own riders and pays them itself.

What replaces it is a report and a tick-box. This column is the tick-box — the
fleet's record that it has settled a period with a rider. No money moves through
us and none is described here: it is a nullable timestamp on a shift, and the
only thing that writes it is a fleet operator saying "we paid this".

Nullable with no backfill, deliberately. NULL means "nobody has said", which is
the truth about every shift that exists today; defaulting it to a date would
invent a payment that never happened.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0047_shift_paid_at"
down_revision: str | Sequence[str] | None = "0046_fleet_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rider_shifts",
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
    )
    # The report this serves is always "what is unpaid in this window", so the
    # index carries the window column too — a partial index would be tighter
    # still, but this stays dialect-neutral for the SQLite test suite.
    op.create_index(
        "ix_rider_shifts_paid_at", "rider_shifts", ["paid_at", "ended_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_rider_shifts_paid_at", table_name="rider_shifts")
    op.drop_column("rider_shifts", "paid_at")
