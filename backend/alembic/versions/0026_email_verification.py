"""portal email verification: tokens table + verified stamp on both portals

Revision ID: 0026_email_verification
Revises: 0025_stores_orders
Create Date: 2026-08-11

Adds address confirmation to the two self-serve portals:

* ``email_verifications`` — single-use, hashed, expiring tokens. One table for
  both audiences; the row points at its account by ``(audience, account_id)``
  rather than a foreign key, because the parent is either ``developer_accounts``
  or ``seller_accounts`` and a column cannot reference both.
* ``developer_accounts.email_verified_at`` / ``seller_accounts.email_verified_at``
  — NULL until the link is opened. Minting an API key and opening a store to
  customers are gated on it.

Existing accounts are left NULL, i.e. unverified: they predate the flow and can
confirm from the dashboard in one click. Backfilling them as verified would mark
addresses nobody has actually answered, which is the one thing this migration
exists to stop.
"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0026_email_verification"
down_revision: str | Sequence[str] | None = "0025_stores_orders"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_email_audience_ddl = sa.Enum("developer", "seller", name="email_audience")
email_audience = postgresql.ENUM(
    "developer", "seller", name="email_audience", create_type=False
)


def upgrade() -> None:
    bind = op.get_bind()
    _email_audience_ddl.create(bind, checkfirst=True)

    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("audience", email_audience, nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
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
        "ix_email_verifications_token_hash",
        "email_verifications",
        ["token_hash"],
        unique=True,
    )
    op.create_index(
        "ix_email_verifications_account",
        "email_verifications",
        ["audience", "account_id"],
    )

    op.add_column(
        "developer_accounts",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "seller_accounts",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("seller_accounts", "email_verified_at")
    op.drop_column("developer_accounts", "email_verified_at")
    op.drop_index(
        "ix_email_verifications_account", table_name="email_verifications"
    )
    op.drop_index(
        "ix_email_verifications_token_hash", table_name="email_verifications"
    )
    op.drop_table("email_verifications")
    _email_audience_ddl.drop(op.get_bind(), checkfirst=True)
