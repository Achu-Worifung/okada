"""developer_accounts becomes fleet_users

Revision ID: 0045_fleet_users
Revises: 0044_tenant_settings
Create Date: 2026-09-02

The developer portal *is* the fleet console — same login, same table, re-aimed.
Renaming it rather than building a second account system is the largest single
reuse in the pivot: PBKDF2 hashing off the event loop, email verification, auth
rate limiting and API-key ownership all carry over untouched.

Three changes beyond the name.

``role`` (owner / dispatcher / viewer). Existing rows become ``owner``, which is
true of them: each is the only account its fleet has. The checks that read it
land with the console routes in the next slice — a column with no reader yet is
better than a role guessed retroactively onto live accounts.

``UNIQUE (tenant_id, email)`` replaces the global unique on ``email``, for the
same reason a rider's phone stopped being globally unique in ``0042``: one
person may own a fleet and dispatch for another, and those are two accounts. The
old constraint would have made the second fleet's invitation fail against a row
it is not allowed to see. Note where that uniqueness actually lives: in a unique *index*, not a
constraint, because ``unique=True, index=True`` on the model produces one index
doing both jobs. Reaching for ``DROP CONSTRAINT`` finds nothing — the same trap
``0042`` hit from the other side on ``users.phone``, where an index survived a
dropped constraint and went on enforcing the old rule.

``email_audience`` gains a ``fleet`` label in place of ``developer``.
Verification links already issued carry the old spelling and stop resolving;
they live twenty-four hours and there are no production users.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0045_fleet_users"
down_revision: str | Sequence[str] | None = "0044_tenant_settings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FLEET_ROLE = ("owner", "dispatcher", "viewer")


def upgrade() -> None:
    op.rename_table("developer_accounts", "fleet_users")
    op.execute(
        "ALTER INDEX ix_developer_accounts_tenant_id "
        "RENAME TO ix_fleet_users_tenant_id"
    )
    op.execute(
        "ALTER TABLE fleet_users "
        "RENAME CONSTRAINT fk_developer_accounts_tenant_id "
        "TO fk_fleet_users_tenant_id"
    )

    role = sa.Enum(*_FLEET_ROLE, name="fleet_role")
    role.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "fleet_users",
        sa.Column("role", role, server_default="owner", nullable=False),
    )

    # Global uniqueness on email lives in a unique *index*, not a constraint —
    # SQLAlchemy's ``unique=True, index=True`` produces one index that does both
    # jobs. So there is nothing to DROP CONSTRAINT here, and looking for one is
    # how this migration failed the first time it ran. Drop the index and put
    # back a plain one: login still looks an account up by email before knowing
    # its tenant, so the lookup wants the index without the uniqueness.
    op.drop_index("ix_developer_accounts_email", table_name="fleet_users")
    op.create_index("ix_fleet_users_email", "fleet_users", ["email"])
    op.create_unique_constraint(
        "uq_fleet_users_tenant_email", "fleet_users", ["tenant_id", "email"]
    )

    op.execute("ALTER TYPE email_audience RENAME VALUE 'developer' TO 'fleet'")


def downgrade() -> None:
    op.execute("ALTER TYPE email_audience RENAME VALUE 'fleet' TO 'developer'")
    op.drop_constraint("uq_fleet_users_tenant_email", "fleet_users", type_="unique")
    op.drop_index("ix_fleet_users_email", table_name="fleet_users")
    op.create_index(
        "ix_developer_accounts_email", "fleet_users", ["email"], unique=True
    )
    op.drop_column("fleet_users", "role")
    op.execute("DROP TYPE IF EXISTS fleet_role")
    op.execute(
        "ALTER TABLE fleet_users "
        "RENAME CONSTRAINT fk_fleet_users_tenant_id "
        "TO fk_developer_accounts_tenant_id"
    )
    op.execute(
        "ALTER INDEX ix_fleet_users_tenant_id "
        "RENAME TO ix_developer_accounts_tenant_id"
    )
    op.rename_table("fleet_users", "developer_accounts")
