"""give a scheduled pickup a timezone

Revision ID: 0052_scheduled_at_tz
Revises: 0051_founding_tenant_plan
Create Date: 2026-09-04

``deliveries.scheduled_at`` was the one timestamp in the schema declared without
``timezone=True``, and the omission was invisible until two things arrived:

* **The exceptions endpoint.** Its "late" bucket compares the column against an
  aware ``datetime.now(UTC)``, and PostgreSQL refuses to compare an aware value
  with a naive column — a 500 that the offline SQLite suite cannot reproduce,
  because SQLite has no timestamp type to disagree about.
* **Multi-tenancy.** A naive time is only unambiguous where everyone shares a
  clock. A Ghanaian fleet scheduling a 7am pickup, on a server we run in UTC,
  is exactly the case the column had no way to record.

The stored values are read back as UTC, which is what they already were: every
writer is ``DeliveryCreate``, whose Pydantic ``datetime`` arrives from JSON, and
the dispatch ETA that consumes it (``_enqueue_dispatch_after_commit``) has
always treated it as UTC. So the conversion states that explicitly rather than
reinterpreting anything.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0052_scheduled_at_tz"
down_revision: str | Sequence[str] | None = "0051_founding_tenant_plan"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "deliveries",
        "scheduled_at",
        existing_type=sa.DateTime(),
        type_=sa.DateTime(timezone=True),
        existing_nullable=True,
        postgresql_using="scheduled_at AT TIME ZONE 'UTC'",
    )


def downgrade() -> None:
    op.alter_column(
        "deliveries",
        "scheduled_at",
        existing_type=sa.DateTime(timezone=True),
        type_=sa.DateTime(),
        existing_nullable=True,
        postgresql_using="scheduled_at AT TIME ZONE 'UTC'",
    )
