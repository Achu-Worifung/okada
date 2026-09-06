"""console sessions, and the record of us looking at a fleet's data

Revision ID: 0046_fleet_sessions
Revises: 0045_fleet_users
Create Date: 2026-09-02

Two tables that are opposites, which is why they arrive together.

``fleet_sessions`` is tenant-scoped like everything operational, and gets a
policy in this migration rather than through the ``0040``–``0043`` sequence:
a table created after tenancy exists is born with its ``tenant_id`` and its
policy, and never needs the nullable / backfill / constrain dance.

It carries a policy at all — rather than joining ``api_keys`` and
``email_verifications`` outside row-level security — because the token names its
own tenant (see ``app/modules/fleet/sessions.py``). The lookup is scoped before
it runs, so there is nothing to exempt. Three tables outside the guarantee was
the point at which the design deserved a second look, and this is what that look
produced.

``impersonation_sessions`` is deliberately **global**. It records our own staff
crossing between fleets, so filing it under one of them would be incoherent —
and a fleet has to be able to read who looked at its data without being able to
delete the record. ``ON DELETE RESTRICT`` on its tenant for the same reason:
removing a churned tenant must not take the evidence with it.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0046_fleet_sessions"
down_revision: str | Sequence[str] | None = "0045_fleet_users"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Kept identical to 0043's, because a policy that drifted from the others would
# be the one nobody notices is wrong.
_TENANT_GUC = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    op.create_table(
        "fleet_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "fleet_user_id",
            sa.Uuid(),
            sa.ForeignKey("fleet_users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Only the digest. A dump of this table is a list of hashes that cannot
        # be replayed against the API.
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("token_prefix", sa.String(20), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("user_agent", sa.String(255), nullable=True),
        sa.Column("ip_hash", sa.String(64), nullable=True),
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
    op.create_index("ix_fleet_sessions_tenant_id", "fleet_sessions", ["tenant_id"])
    op.create_index(
        "ix_fleet_sessions_fleet_user_id", "fleet_sessions", ["fleet_user_id"]
    )
    op.create_index(
        "ix_fleet_sessions_token_hash", "fleet_sessions", ["token_hash"], unique=True
    )

    op.execute(sa.text("ALTER TABLE fleet_sessions ENABLE ROW LEVEL SECURITY"))
    op.execute(sa.text("ALTER TABLE fleet_sessions FORCE ROW LEVEL SECURITY"))
    op.execute(
        sa.text(
            f"""
            CREATE POLICY tenant_isolation ON fleet_sessions
            USING (tenant_id = {_TENANT_GUC})
            WITH CHECK (tenant_id = {_TENANT_GUC})
            """
        )
    )

    op.create_table(
        "impersonation_sessions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "tenant_id",
            sa.Uuid(),
            sa.ForeignKey("tenants.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("actor", sa.String(64), nullable=False),
        # Free text, not a dropdown: "why were you in this fleet's data on the
        # 4th?" should have an answer recorded before the question was asked.
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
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
        "ix_impersonation_sessions_tenant_id", "impersonation_sessions", ["tenant_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_impersonation_sessions_tenant_id", table_name="impersonation_sessions"
    )
    op.drop_table("impersonation_sessions")
    op.execute(sa.text("DROP POLICY IF EXISTS tenant_isolation ON fleet_sessions"))
    op.drop_index("ix_fleet_sessions_token_hash", table_name="fleet_sessions")
    op.drop_index("ix_fleet_sessions_fleet_user_id", table_name="fleet_sessions")
    op.drop_index("ix_fleet_sessions_tenant_id", table_name="fleet_sessions")
    op.drop_table("fleet_sessions")
