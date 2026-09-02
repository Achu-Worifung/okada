"""row-level security: the guarantee under the convention

Revision ID: 0043_rls
Revises: 0042_tenant_id_not_null
Create Date: 2026-09-02

Slice 2 made tenancy a convention — a column default stamps ``tenant_id`` on
insert, and nothing enforces it on read. This makes it a guarantee.

The application already filters every ORM read by tenant
(``app.core.tenancy``). That layer is convenient and therefore easy to get
subtly wrong: a raw ``text()`` query, a ``session.get`` on the wrong path, a
future contributor who does not know it exists. This layer is inconvenient and
therefore hard to get wrong. A bug in the first one now returns **zero rows**
rather than another fleet's rows, which is the entire point.

``FORCE ROW LEVEL SECURITY`` is the load-bearing word. Plain ``ENABLE`` exempts
the table's *owner* from its own policies — and Alembic, and quite possibly the
application, connect as the owner, so ``ENABLE`` alone would produce a database
that looks protected and is not. With ``FORCE``, the only roles that still
bypass are superusers and roles holding ``BYPASSRLS``. That converts the
deployment requirement into something a machine can check, and
``app.main.lifespan`` checks it: in production the app refuses to boot if the
role it connected as can bypass.

An unbound connection sees nothing. The comparison against a NULL tenant yields
NULL, which is not true, so no row matches — see ``TENANT_GUC`` for why that
takes a ``NULLIF`` as well as the missing-ok flag.

Two tables are deliberately left without a policy: ``api_keys`` and
``email_verifications``. Both are read at a moment when the tenant is by
definition unknown — an API key is found by hashing the token the caller
presented, a confirmation link is opened by a browser with no session — so a
policy on them would mean the lookup that resolves the tenant requires the
tenant. They keep ``tenant_id`` and the application filter. See
``RLS_EXEMPT_TABLES`` for why that trade is narrow.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from app.core.tenancy import LEGACY_RLS_TABLES

revision: str = "0043_rls"
down_revision: str | Sequence[str] | None = "0042_tenant_id_not_null"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POLICY = "tenant_isolation"

# The active tenant, as the policies read it.
#
# ``NULLIF(..., '')`` is not decoration. ``current_setting(x, true)`` returns
# NULL only while the setting has never existed on that connection; once a
# transaction has set it, later transactions on the same pooled connection see
# an **empty string** instead. Casting that to uuid raises
# ``invalid input syntax for type uuid: ""`` — so without the NULLIF, a query
# that forgot to bind a tenant would fail with a 500 on a reused connection and
# quietly return zero rows on a fresh one. Same intent, two different symptoms,
# depending on pool luck. With it, both cases are NULL, no row matches, and the
# answer is a consistent empty result.
TENANT_GUC = "NULLIF(current_setting('app.tenant_id', true), '')::uuid"


def upgrade() -> None:
    for table in LEGACY_RLS_TABLES:
        op.execute(sa.text(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY"))
        op.execute(
            sa.text(
                f"""
                CREATE POLICY {POLICY} ON {table}
                USING (tenant_id = {TENANT_GUC})
                WITH CHECK (tenant_id = {TENANT_GUC})
                """
            )
        )


def downgrade() -> None:
    for table in LEGACY_RLS_TABLES:
        op.execute(sa.text(f"DROP POLICY IF EXISTS {POLICY} ON {table}"))
        op.execute(sa.text(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY"))
        op.execute(sa.text(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY"))
