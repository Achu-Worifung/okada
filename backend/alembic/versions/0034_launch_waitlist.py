"""pre-launch waitlist signups

Revision ID: 0034_launch_waitlist
Revises: 0033_store_hours
Create Date: 2026-08-15

``waitlist_entries`` — one person who asked to be told when OkadaDrop opens,
from the marketing site's "Reserve your spot" form, tagged with the side of the
marketplace they signed up for (buyer, seller or rider). The email is unique:
a repeat signup updates the row it already has rather than adding a second one.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0034_launch_waitlist"
down_revision: str | Sequence[str] | None = "0033_store_hours"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_waitlist_role_ddl = sa.Enum("buyer", "seller", "rider", name="waitlist_role")
waitlist_role = postgresql.ENUM(
    "buyer", "seller", "rider", name="waitlist_role", create_type=False
)


def upgrade() -> None:
    _waitlist_role_ddl.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "waitlist_entries",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", waitlist_role, nullable=False),
        sa.Column("first_name", sa.String(length=80), nullable=False),
        sa.Column("last_name", sa.String(length=80), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("source", sa.String(length=40), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_waitlist_entries_email", "waitlist_entries", ["email"], unique=True
    )


def downgrade() -> None:
    op.drop_index("ix_waitlist_entries_email", table_name="waitlist_entries")
    op.drop_table("waitlist_entries")
    _waitlist_role_ddl.drop(op.get_bind(), checkfirst=True)
