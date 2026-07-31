"""developer_accounts (self-serve partner portal) + api_keys.account_id

Also the merge point for the two branches that both revised 0012 — 0013_api_keys
and 0013_stop_status_enum were authored in parallel, leaving the history with two
heads and ``alembic upgrade head`` ambiguous. This revision descends from both,
so there is a single head again.

Revision ID: 0014_developer_accounts
Revises: 0013_api_keys, 0013_stop_status_enum
Create Date: 2026-07-30

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_developer_accounts"
down_revision: str | Sequence[str] | None = ("0013_api_keys", "0013_stop_status_enum")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "developer_accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("company", sa.String(length=120), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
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
        "ix_developer_accounts_email", "developer_accounts", ["email"], unique=True
    )
    op.create_index(
        "ix_developer_accounts_user_id", "developer_accounts", ["user_id"]
    )

    # Nullable: keys minted by an operator through /admin/api-keys have no portal
    # account behind them, and existing rows are exactly those.
    op.add_column(
        "api_keys",
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("developer_accounts.id", ondelete="CASCADE"),
            nullable=True,
        ),
    )
    op.create_index("ix_api_keys_account_id", "api_keys", ["account_id"])


def downgrade() -> None:
    op.drop_index("ix_api_keys_account_id", table_name="api_keys")
    op.drop_column("api_keys", "account_id")
    op.drop_index("ix_developer_accounts_user_id", table_name="developer_accounts")
    op.drop_index("ix_developer_accounts_email", table_name="developer_accounts")
    op.drop_table("developer_accounts")
