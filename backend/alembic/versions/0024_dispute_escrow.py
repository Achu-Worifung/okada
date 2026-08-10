"""dispute escrow: delivered_at, dispute outcome, refunded payments, escrow knobs

Revision ID: 0024_dispute_escrow
Revises: 0023_rider_available_ttl
Create Date: 2026-08-09

A completed fare stops being immediately spendable. It clears after
``platform_settings.payout_clearing_hours``, and a dispute filed within
``dispute_window_hours`` freezes it until an operator says whose money it is.

Four things this needs that the schema didn't have:

* ``deliveries.delivered_at`` — the instant the rider completed. Both clocks
  measure from it, so it has to be a fact that never moves; ``updated_at`` can't
  serve, because a later rating or payment write would restart a rider's
  clearing period. Backfilled from the delivery's own DELIVERED event.
* ``rider_disputes.outcome`` — where the money goes. Separate from ``status``
  because RESOLVED ("closed with action taken") covers banning a rider and
  refunding a sender alike, and a payout hold cannot guess which.
* ``payment_status`` gains ``refunded`` — previously a reversal was recorded as
  ``failed``, which reads on a balance sheet as a payment that never settled.
* the two escrow knobs on ``platform_settings``.

Server defaults match the config defaults throughout, so the existing settings
row upgrades in place and a deployment that never opens the console keeps its
current behaviour apart from the 24h clearing period itself.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0024_dispute_escrow"
down_revision: str | Sequence[str] | None = "0023_rider_available_ttl"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mirror app.modules.enums.DisputeOutcome — the *values*, since str_enum
# persists members' values rather than their names. Same as 0022_dispute_enums.
DISPUTE_OUTCOME = ("release_to_rider", "refund_sender")


def upgrade() -> None:
    # --- deliveries.delivered_at -----------------------------------------
    op.add_column(
        "deliveries",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_deliveries_delivered_at", "deliveries", ["delivered_at"], unique=False
    )
    # Backfill from the status timeline: the earliest DELIVERED event is when the
    # rider actually finished. A delivered row with no such event keeps NULL, and
    # the balance query reads NULL as "already cleared" — an old fare a rider has
    # long since been paid for must not be re-frozen by this migration.
    op.execute(
        """
        UPDATE deliveries AS d
        SET delivered_at = e.first_delivered
        FROM (
            SELECT delivery_id, MIN(created_at) AS first_delivered
            FROM delivery_events
            WHERE status = 'delivered'
            GROUP BY delivery_id
        ) AS e
        WHERE e.delivery_id = d.id
          AND d.status = 'delivered'
        """
    )

    # --- rider_disputes.outcome ------------------------------------------
    postgresql.ENUM(*DISPUTE_OUTCOME, name="dispute_outcome").create(
        op.get_bind(), checkfirst=True
    )
    op.add_column(
        "rider_disputes",
        sa.Column(
            "outcome",
            postgresql.ENUM(
                *DISPUTE_OUTCOME, name="dispute_outcome", create_type=False
            ),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_rider_disputes_outcome", "rider_disputes", ["outcome"], unique=False
    )
    # Disputes closed before this migration were decided without any money
    # moving, so the fare was in practice the rider's. Say so explicitly rather
    # than leaving NULL, which the hold query would otherwise have to guess at.
    op.execute(
        """
        UPDATE rider_disputes
        SET outcome = 'release_to_rider'
        WHERE status IN ('resolved', 'dismissed')
        """
    )

    # --- payment_status gains 'refunded' ---------------------------------
    # ALTER TYPE ... ADD VALUE cannot run inside a transaction block, and Alembic
    # wraps every migration in one. Autocommit for this statement only.
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE payment_status ADD VALUE IF NOT EXISTS 'refunded'")

    # --- escrow knobs -----------------------------------------------------
    op.add_column(
        "platform_settings",
        sa.Column(
            "payout_clearing_hours", sa.Integer(), nullable=False, server_default="24"
        ),
    )
    op.add_column(
        "platform_settings",
        sa.Column(
            "dispute_window_hours", sa.Integer(), nullable=False, server_default="24"
        ),
    )


def downgrade() -> None:
    op.drop_column("platform_settings", "dispute_window_hours")
    op.drop_column("platform_settings", "payout_clearing_hours")

    # Postgres cannot drop a value from an enum type. Anything already marked
    # 'refunded' is walked back to 'failed' — the state it would have carried
    # before this revision — so the column still type-checks against the old set.
    # The type itself keeps the extra label; harmless, and re-running upgrade()
    # is a no-op thanks to IF NOT EXISTS.
    op.execute("UPDATE payments SET status = 'failed' WHERE status = 'refunded'")
    op.execute(
        "UPDATE deliveries SET payment_status = 'failed' WHERE payment_status = 'refunded'"
    )

    op.drop_index("ix_rider_disputes_outcome", table_name="rider_disputes")
    op.drop_column("rider_disputes", "outcome")
    postgresql.ENUM(*DISPUTE_OUTCOME, name="dispute_outcome").drop(
        op.get_bind(), checkfirst=True
    )

    op.drop_index("ix_deliveries_delivered_at", table_name="deliveries")
    op.drop_column("deliveries", "delivered_at")
