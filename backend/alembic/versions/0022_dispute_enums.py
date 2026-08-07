"""dispute_status + dispute_reason enum types for rider_disputes

The model has always declared ``status`` and ``reason`` as ``str_enum(...,
"dispute_status")`` / ``str_enum(..., "dispute_reason")``, but 0018 created both
columns as plain VARCHAR and no migration ever created the types. Every
statement therefore bound the values as ``$n::dispute_status`` and Postgres
rejected it at parse time with ``type "dispute_status" does not exist`` — so the
admin overview (which counts open disputes) and filing a dispute both failed
with a 500. Same shape as 0013_stop_status_enum.

Revision ID: 0022_dispute_enums
Revises: 0021_inactive_rider_waitlist
Create Date: 2026-08-06

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0022_dispute_enums"
down_revision: str | None = "0021_inactive_rider_waitlist"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mirror app.modules.enums.DisputeStatus / DisputeReason — the *values*, since
# str_enum persists members' values rather than their names.
DISPUTE_STATUS = ("open", "under_review", "resolved", "dismissed")
DISPUTE_REASON = (
    "damaged",
    "lost",
    "not_delivered",
    "late",
    "rude_behaviour",
    "unsafe_riding",
    "overcharged",
    "other",
)


def upgrade() -> None:
    postgresql.ENUM(*DISPUTE_STATUS, name="dispute_status").create(
        op.get_bind(), checkfirst=True
    )
    postgresql.ENUM(*DISPUTE_REASON, name="dispute_reason").create(
        op.get_bind(), checkfirst=True
    )

    # The VARCHAR default ('open') can't be cast to the new type automatically,
    # so drop it, change the type, then restore it as an enum literal.
    op.alter_column("rider_disputes", "status", server_default=None)
    op.alter_column(
        "rider_disputes",
        "status",
        existing_type=sa.String(length=16),
        type_=postgresql.ENUM(
            *DISPUTE_STATUS, name="dispute_status", create_type=False
        ),
        existing_nullable=False,
        postgresql_using="status::dispute_status",
    )
    op.alter_column(
        "rider_disputes",
        "status",
        server_default=sa.text("'open'::dispute_status"),
    )

    op.alter_column(
        "rider_disputes",
        "reason",
        existing_type=sa.String(length=32),
        type_=postgresql.ENUM(
            *DISPUTE_REASON, name="dispute_reason", create_type=False
        ),
        existing_nullable=False,
        postgresql_using="reason::dispute_reason",
    )


def downgrade() -> None:
    op.alter_column(
        "rider_disputes",
        "reason",
        existing_type=postgresql.ENUM(
            *DISPUTE_REASON, name="dispute_reason", create_type=False
        ),
        type_=sa.String(length=32),
        existing_nullable=False,
        postgresql_using="reason::text",
    )

    op.alter_column("rider_disputes", "status", server_default=None)
    op.alter_column(
        "rider_disputes",
        "status",
        existing_type=postgresql.ENUM(
            *DISPUTE_STATUS, name="dispute_status", create_type=False
        ),
        type_=sa.String(length=16),
        existing_nullable=False,
        postgresql_using="status::text",
    )
    op.alter_column("rider_disputes", "status", server_default="open")

    postgresql.ENUM(*DISPUTE_REASON, name="dispute_reason").drop(
        op.get_bind(), checkfirst=True
    )
    postgresql.ENUM(*DISPUTE_STATUS, name="dispute_status").drop(
        op.get_bind(), checkfirst=True
    )
