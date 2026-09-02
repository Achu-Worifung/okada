"""constrain tenant_id, and let a rider work for two fleets

Revision ID: 0042_tenant_id_not_null
Revises: 0041_backfill_tenant_id
Create Date: 2026-09-02

Step three of three. Every row now carries a tenant, so the column can be made
``NOT NULL`` and pointed at ``tenants`` for real.

``ondelete="RESTRICT"`` on all twenty-four foreign keys, deliberately. Deleting
a tenant must never silently take a fleet's operational history with it —
removing a churned fleet's data is an ordered, audited operation we owe them
contractually, not something a stray ``DELETE`` can trigger as a side effect.
The database should refuse.

**The phone-uniqueness change is the interesting half.** ``users.phone`` has
been globally unique since ``0001``, which quietly asserts that one phone number
is one person on one platform. Under multi-tenancy that is wrong in an ordinary
way: a rider in Accra may well ride for two fleets, and the second fleet to try
to onboard them would hit a constraint violation naming a row it is not allowed
to see. So uniqueness becomes ``(tenant_id, phone)``.

What this migration does *not* do is teach the login flow about it. OTP sign-in
starts from a phone number, before any tenant is known, so a number belonging to
two fleets now has an ambiguous answer to "who is this?". With a single tenant
that case cannot arise, so the constraint can land here safely and the auth flow
that resolves it lands with the rest of the multi-tenant auth work. Until then
the schema permits something the API cannot yet produce, which is the right way
round: the reverse would be a data migration under time pressure.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.tenancy import LEGACY_TENANT_TABLES

revision: str = "0042_tenant_id_not_null"
down_revision: str | Sequence[str] | None = "0041_backfill_tenant_id"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in LEGACY_TENANT_TABLES:
        op.alter_column(table, "tenant_id", existing_type=sa.Uuid(), nullable=False)
        op.create_foreign_key(
            f"fk_{table}_tenant_id",
            table,
            "tenants",
            ["tenant_id"],
            ["id"],
            ondelete="RESTRICT",
        )

    # A phone number identifies a person *within a fleet*, not globally.
    #
    # There are two things enforcing the old rule, not one. ``users_phone_key``
    # is the table constraint; ``ix_users_phone`` is a separate *unique index*
    # created because the model declared ``unique=True, index=True``. Dropping
    # only the constraint leaves the index quietly enforcing global uniqueness,
    # and the second fleet to onboard a rider who already rides for another
    # still gets a duplicate-key error — from an index nobody remembered.
    # The index is recreated non-unique, because OTP login looks a user up by
    # phone before it knows the tenant and still wants that lookup indexed.
    op.drop_constraint("users_phone_key", "users", type_="unique")
    op.drop_index("ix_users_phone", table_name="users")
    op.create_index("ix_users_phone", "users", ["phone"])
    op.create_unique_constraint(
        "uq_users_tenant_phone", "users", ["tenant_id", "phone"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_users_tenant_phone", "users", type_="unique")
    # Only restorable while one tenant exists — with two fleets sharing a rider
    # there is no globally unique phone to go back to, and the right answer is
    # to fix forward rather than to drop a row.
    op.drop_index("ix_users_phone", table_name="users")
    op.create_index("ix_users_phone", "users", ["phone"], unique=True)
    op.create_unique_constraint("users_phone_key", "users", ["phone"])

    for table in LEGACY_TENANT_TABLES:
        op.drop_constraint(f"fk_{table}_tenant_id", table, type_="foreignkey")
        op.alter_column(table, "tenant_id", existing_type=sa.Uuid(), nullable=True)
