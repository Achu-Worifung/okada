"""give billing and metering the enum types their models declare

Revision ID: 0053_billing_enum_types
Revises: 0052_scheduled_at_tz
Create Date: 2026-09-05

``0049`` and ``0050`` created ``usage_events.kind``, ``invoices.status`` and
``payments_received.rail`` as ``VARCHAR(20)``. Their models declare native
PostgreSQL enums — ``str_enum(UsageKind, "usage_kind")`` and the other two —
like every other enum in this schema.

So SQLAlchemy sends ``$5::invoice_status`` on every insert, PostgreSQL has no
such type, and **the insert fails**. Billing could not issue an invoice and
metering could not record a usage event on any real deployment; the offline
suite never saw it because SQLite renders an ``Enum`` as VARCHAR plus a CHECK
constraint, so the mismatch is invisible there. It was found by trying to issue
an invoice by hand against PostgreSQL 16.

The models are not the outlier — twenty other enums in this schema are native
types, and ``str_enum`` exists to make them so — so the columns are converted
rather than the models loosened. Both tables were added after the pivot began
and neither has production rows, but the conversion is written to preserve any
that exist rather than assuming that stays true.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0053_billing_enum_types"
down_revision: str | Sequence[str] | None = "0052_scheduled_at_tz"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: (type name, members, table, column). Members are the enum *values*, which is
#: what ``str_enum`` persists — not the Python member names.
_ENUMS = (
    (
        "usage_kind",
        ("sms", "geocode", "call_minute"),
        "usage_events",
        "kind",
    ),
    (
        "invoice_status",
        ("draft", "open", "paid", "part_paid", "void", "uncollectible"),
        "invoices",
        "status",
    ),
    (
        "payment_rail",
        ("bank_transfer", "paystack_ghs", "mobile_money", "card", "reseller"),
        "payments_received",
        "rail",
    ),
)


def upgrade() -> None:
    for name, members, table, column in _ENUMS:
        enum = sa.Enum(*members, name=name)
        enum.create(op.get_bind(), checkfirst=True)
        op.alter_column(
            table,
            column,
            existing_type=sa.String(20),
            type_=enum,
            existing_nullable=False,
            # An explicit cast: PostgreSQL will not silently reinterpret text as
            # an enum, and a row holding a value outside the set should fail
            # loudly here rather than after the type says it cannot.
            postgresql_using=f"{column}::text::{name}",
        )


def downgrade() -> None:
    for name, _members, table, column in _ENUMS:
        op.alter_column(
            table,
            column,
            existing_type=sa.Enum(name=name),
            type_=sa.String(20),
            existing_nullable=False,
            postgresql_using=f"{column}::text",
        )
        sa.Enum(name=name).drop(op.get_bind(), checkfirst=True)
