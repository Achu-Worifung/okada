"""stop_status enum type for delivery_stops.status

The model has always declared ``status`` as ``str_enum(StopStatus,
"stop_status")``, but 0005 created the column as a plain VARCHAR and no
migration ever created the type. Every INSERT therefore bound the value as
``$n::stop_status`` and Postgres rejected the statement at parse time with
``type "stop_status" does not exist`` — so booking any multi-drop order failed
with a 500 while single-drop orders (which write no stops) were unaffected.

Revision ID: 0013_stop_status_enum
Revises: 0012_call_sessions
Create Date: 2026-07-30

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013_stop_status_enum"
down_revision: str | None = "0012_call_sessions"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mirrors app.modules.enums.StopStatus — the *values*, since str_enum persists
# members' values rather than their names.
STOP_STATUS = ("pending", "in_transit", "delivered")


def upgrade() -> None:
    postgresql.ENUM(*STOP_STATUS, name="stop_status").create(
        op.get_bind(), checkfirst=True
    )
    op.alter_column(
        "delivery_stops",
        "status",
        existing_type=sa.String(length=20),
        type_=postgresql.ENUM(*STOP_STATUS, name="stop_status", create_type=False),
        existing_nullable=False,
        postgresql_using="status::stop_status",
    )


def downgrade() -> None:
    op.alter_column(
        "delivery_stops",
        "status",
        existing_type=postgresql.ENUM(*STOP_STATUS, name="stop_status", create_type=False),
        type_=sa.String(length=20),
        existing_nullable=False,
        postgresql_using="status::text",
    )
    postgresql.ENUM(*STOP_STATUS, name="stop_status").drop(
        op.get_bind(), checkfirst=True
    )
