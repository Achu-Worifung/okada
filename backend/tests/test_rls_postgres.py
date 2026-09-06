"""Row-level security, against a real PostgreSQL.

The rest of the suite runs on SQLite, which has no GUCs and no policies, so it
can only ever test the *application* filter — the convenient layer, and
therefore the one that is easy to get subtly wrong. This file tests the layer
that does not care whether the application remembered anything.

Skipped unless ``TEST_POSTGRES_URL`` names a server. CI runs it in the
``migrations`` job, which already has PostgreSQL 16 up.

Everything here connects as a **non-superuser**. ``FORCE ROW LEVEL SECURITY``
binds the table owner to its own policies, but superusers and ``BYPASSRLS``
roles ignore them entirely — so a test run as the owning superuser would pass
against a database with no isolation at all.
"""
from __future__ import annotations

import os
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.tenancy import DEFAULT_TENANT_ID, RLS_EXEMPT_TABLES, RLS_TABLES

pytestmark = [
    pytest.mark.postgres,
    pytest.mark.skipif(
        not os.getenv("TEST_POSTGRES_URL"),
        reason="needs a live PostgreSQL (set TEST_POSTGRES_URL)",
    ),
]

RIVAL_ID = uuid.UUID("00000000-0000-0000-0000-0000000000ff")
APP_ROLE = "rls_probe"
APP_PASSWORD = "probe"  # noqa: S105 - a throwaway local role, never a real credential


def _admin_url() -> str:
    return os.environ["TEST_POSTGRES_URL"]


def _probe_url() -> str:
    """The same database, as the unprivileged role."""
    url = _admin_url()
    scheme, _, rest = url.partition("://")
    _, _, hostpart = rest.partition("@") if "@" in rest else ("", "", rest)
    return f"{scheme}://{APP_ROLE}:{APP_PASSWORD}@{hostpart}"


@pytest.fixture
async def probe():
    """A second fleet, a row for each, and a role that policies actually bind."""
    admin = create_async_engine(_admin_url(), isolation_level="AUTOCOMMIT")
    async with admin.begin() as conn:
        await conn.execute(
            text(
                "INSERT INTO tenants (id,name,slug,country_code,currency,timezone,"
                "status,billing_mode,sms_sender_id_status,created_at,updated_at) "
                "VALUES (:id,'Rival','rival-rls','GH','GHS','Africa/Accra','trial',"
                "'direct','none',now(),now()) ON CONFLICT DO NOTHING"
            ),
            {"id": RIVAL_ID},
        )
        for tenant_id, phone, name in (
            (DEFAULT_TENANT_ID, "+233240007001", "Ours"),
            (RIVAL_ID, "+233240007002", "Theirs"),
        ):
            await conn.execute(
                text(
                    "INSERT INTO users (id,tenant_id,phone,name,role,is_banned,"
                    "sender_walkthrough_seen,rider_cashout_walkthrough_seen,"
                    "rider_first_ride_celebrated,created_at,updated_at) "
                    "VALUES (gen_random_uuid(),:t,:p,:n,'sender',false,false,false,"
                    "false,now(),now()) ON CONFLICT DO NOTHING"
                ),
                {"t": tenant_id, "p": phone, "n": name},
            )
        await conn.execute(text(f"DROP ROLE IF EXISTS {APP_ROLE}"))
        await conn.execute(
            text(
                f"CREATE ROLE {APP_ROLE} LOGIN PASSWORD '{APP_PASSWORD}' "
                "NOSUPERUSER NOBYPASSRLS"
            )
        )
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}"))
        await conn.execute(
            text(
                "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA "
                f"public TO {APP_ROLE}"
            )
        )
    await admin.dispose()

    engine = create_async_engine(_probe_url())
    try:
        yield engine
    finally:
        await engine.dispose()
        admin = create_async_engine(_admin_url(), isolation_level="AUTOCOMMIT")
        async with admin.begin() as conn:
            await conn.execute(text(f"DROP OWNED BY {APP_ROLE}"))
            await conn.execute(text(f"DROP ROLE IF EXISTS {APP_ROLE}"))
        await admin.dispose()


async def _count_as(engine, tenant_id: uuid.UUID | None) -> int:
    async with engine.begin() as conn:
        if tenant_id is not None:
            await conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(tenant_id)},
            )
        return await conn.scalar(text("SELECT count(*) FROM users"))


async def test_each_fleet_sees_only_its_own_rows(probe) -> None:
    assert await _count_as(probe, DEFAULT_TENANT_ID) == 1
    assert await _count_as(probe, RIVAL_ID) == 1


async def test_an_unset_tenant_sees_nothing_rather_than_everything(probe) -> None:
    """The single most important assertion in the file.

    A policy that failed open on a missing GUC would be worse than no policy at
    all, because everything above it would look correct. ``current_setting(...,
    true)`` yields NULL when unset, the comparison yields NULL, and no row
    matches.
    """
    assert await _count_as(probe, None) == 0


async def test_a_tenant_cannot_write_into_another(probe) -> None:
    """``WITH CHECK``, not just ``USING``.

    Reads being scoped is half of it. Without a write check a fleet could insert
    rows *into* a rival's tenant — invisible to itself, and live in the rival's
    console.
    """
    from sqlalchemy.exc import ProgrammingError

    with pytest.raises((ProgrammingError, Exception)):
        async with probe.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(RIVAL_ID)},
            )
            await conn.execute(
                text(
                    "INSERT INTO users (id,tenant_id,phone,name,role,is_banned,"
                    "sender_walkthrough_seen,rider_cashout_walkthrough_seen,"
                    "rider_first_ride_celebrated,created_at,updated_at) "
                    "VALUES (gen_random_uuid(),:t,'+233240007999','Smuggled',"
                    "'sender',false,false,false,false,now(),now())"
                ),
                {"t": str(DEFAULT_TENANT_ID)},
            )


async def test_provisioning_can_write_a_new_tenants_first_rows(probe) -> None:
    """The move ``TenantProvisioningService`` depends on.

    An admin request arrives bound to the founding tenant (``bind_impersonated_
    tenant`` sets exactly that). Provisioning inserts the ``tenants`` row —
    which has no policy, being what everything else is scoped *to* — then
    rebinds the transaction GUC to the new fleet before writing its first
    scoped rows. This proves that sequence is accepted; the negative control
    below proves the rebind is load-bearing and not incidental.

    Everything runs in a transaction that is rolled back, so no probe rows
    persist between runs.
    """
    new_id = uuid.uuid4()
    async with probe.connect() as conn:
        trans = await conn.begin()
        try:
            await conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(DEFAULT_TENANT_ID)},
            )
            await conn.execute(
                text(
                    "INSERT INTO tenants (id,name,slug,country_code,currency,"
                    "timezone,status,billing_mode,sms_sender_id_status,"
                    "created_at,updated_at) VALUES (:id,'Fresh','fresh-rls-ok',"
                    "'GH','GHS','Africa/Accra','trial','direct','none',now(),now())"
                ),
                {"id": new_id},
            )
            await conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(new_id)},
            )
            await conn.execute(
                text(
                    "INSERT INTO users (id,tenant_id,phone,name,role,is_banned,"
                    "sender_walkthrough_seen,rider_cashout_walkthrough_seen,"
                    "rider_first_ride_celebrated,created_at,updated_at) "
                    "VALUES (gen_random_uuid(),:t,'+233240008001','Svc','sender',"
                    "false,false,false,false,now(),now())"
                ),
                {"t": str(new_id)},
            )
            count = await conn.scalar(text("SELECT count(*) FROM users"))
            assert count == 1, "the new fleet should see exactly its own row"
        finally:
            await trans.rollback()


async def test_provisioning_without_the_rebind_is_refused(probe) -> None:
    """The negative control for the test above.

    Skip the GUC rebind — write the new fleet's ``users`` row while the
    transaction is still bound to the founding tenant — and ``WITH CHECK``
    refuses it. This is the failure a provisioning path that forgot to rebind
    would hit on a real deployment, and never on SQLite.
    """
    from sqlalchemy.exc import ProgrammingError

    new_id = uuid.uuid4()
    with pytest.raises((ProgrammingError, Exception)):
        async with probe.begin() as conn:
            await conn.execute(
                text("SELECT set_config('app.tenant_id', :t, true)"),
                {"t": str(DEFAULT_TENANT_ID)},
            )
            await conn.execute(
                text(
                    "INSERT INTO tenants (id,name,slug,country_code,currency,"
                    "timezone,status,billing_mode,sms_sender_id_status,"
                    "created_at,updated_at) VALUES (:id,'Fresh','fresh-rls-bad',"
                    "'GH','GHS','Africa/Accra','trial','direct','none',now(),now())"
                ),
                {"id": new_id},
            )
            # No rebind here — the bug this guards against.
            await conn.execute(
                text(
                    "INSERT INTO users (id,tenant_id,phone,name,role,is_banned,"
                    "sender_walkthrough_seen,rider_cashout_walkthrough_seen,"
                    "rider_first_ride_celebrated,created_at,updated_at) "
                    "VALUES (gen_random_uuid(),:t,'+233240008002','Svc','sender',"
                    "false,false,false,false,now(),now())"
                ),
                {"t": str(new_id)},
            )


async def test_rebind_transaction_tenant_moves_a_live_transaction(probe) -> None:
    """The helper tenant-aware fleet login leans on.

    ``FleetUserService.login`` opens its transaction bound to the founding
    tenant — the ``tenants`` slug lookup is the first query — then calls
    :func:`app.core.tenancy.rebind_transaction_tenant` to the named fleet before
    it reads ``fleet_users`` or inserts a ``fleet_sessions`` row, both policied.
    Without the rebind those run against the founding tenant's GUC: the read
    finds nothing and the session insert is refused by ``WITH CHECK``. This
    proves the rebind actually moves a policied read on a transaction that has
    already begun.
    """
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.tenancy import rebind_transaction_tenant

    async with AsyncSession(probe) as session:
        async with session.begin():
            # The transaction is now open; the ``after_begin`` hook has pinned
            # the GUC to whatever tenant was active (the founding one).
            assert await session.scalar(text("SELECT count(*) FROM users")) == 1
            assert await session.scalar(text("SELECT name FROM users")) == "Ours"

            await rebind_transaction_tenant(session, RIVAL_ID)

            assert await session.scalar(text("SELECT count(*) FROM users")) == 1
            assert await session.scalar(text("SELECT name FROM users")) == "Theirs"


async def test_the_setting_does_not_survive_a_pooled_connection(probe) -> None:
    """Risk D3, the bug that only appears under connection reuse.

    ``set_config(..., true)`` is transaction-local. A session-level ``SET``
    would persist on the connection after it went back to the pool, so with
    PgBouncer in transaction mode the next request — quite possibly another
    fleet's — would inherit this tenant. Borrow twice and confirm the second
    borrow starts clean.
    """
    async with probe.begin() as conn:
        await conn.execute(
            text("SELECT set_config('app.tenant_id', :t, true)"),
            {"t": str(RIVAL_ID)},
        )
        assert await conn.scalar(text("SELECT count(*) FROM users")) == 1

    async with probe.begin() as conn:
        leaked = await conn.scalar(
            text("SELECT current_setting('app.tenant_id', true)")
        )
        assert not leaked, f"tenant {leaked} leaked onto a pooled connection"
        assert await conn.scalar(text("SELECT count(*) FROM users")) == 0


async def test_every_tenant_table_is_actually_protected(probe) -> None:
    """The schema guard, extended from column-level to policy-level.

    Slice 2's guard asserts each table *has* a ``tenant_id``. This asserts the
    database is enforcing it: security enabled, ``FORCE`` set so the owner is
    bound too, and a policy present.
    """
    async with probe.begin() as conn:
        rows = (
            await conn.execute(
                text(
                    "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
                    "  (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) "
                    "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND c.relkind = 'r'"
                )
            )
        ).all()
    state = {r[0]: (r[1], r[2], r[3]) for r in rows}

    for table in RLS_TABLES:
        enabled, forced, policies = state[table]
        assert enabled, f"{table}: row-level security is not enabled"
        assert forced, f"{table}: not FORCEd — the table owner bypasses its own policy"
        assert policies >= 1, f"{table}: no policy"

    for table in RLS_EXEMPT_TABLES:
        # Exempt on purpose — both are read before a tenant is known. If one of
        # these ever gains a policy, authentication stops working for every
        # fleet but the founding one, so the exemption is asserted rather than
        # left as a comment.
        assert not state[table][0], f"{table} is exempt but has RLS enabled"


async def test_every_enum_a_model_declares_exists_in_the_database(probe) -> None:
    """Models and migrations must agree about enum types.

    ``0049`` and ``0050`` created ``usage_events.kind``, ``invoices.status`` and
    ``payments_received.rail`` as ``VARCHAR(20)`` while their models declared
    native PostgreSQL enums. SQLAlchemy therefore sent ``$5::invoice_status`` on
    every insert, PostgreSQL had no such type, and **billing could not issue an
    invoice and metering could not record a usage event** on any real
    deployment.

    Nothing caught it. The offline suite runs on SQLite, which renders an
    ``Enum`` as VARCHAR plus a CHECK constraint — so the mismatch is not merely
    undetected there, it is undetectable. It was found by trying to issue an
    invoice by hand against PostgreSQL 16, which is not a repeatable way to
    find the next one.

    This is the repeatable way: read the names out of the mapped columns and
    check the database has them. It is the same shape as the tenant-id and
    row-level-security guards above, and for the same reason — a schema
    invariant is worth asserting where it is actually enforced.
    """
    from sqlalchemy import Enum as SAEnum

    import app.models  # noqa: F401 - registers every mapper
    from app.core.database import Base

    declared: dict[str, str] = {}
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if isinstance(column.type, SAEnum) and column.type.name:
                declared[column.type.name] = f"{table.name}.{column.name}"
    assert declared, "no enum columns found — this guard would pass vacuously"

    async with probe.begin() as conn:
        present = {
            row[0]
            for row in (
                await conn.execute(text("SELECT typname FROM pg_type WHERE typtype = 'e'"))
            ).all()
        }

    missing = {name: where for name, where in declared.items() if name not in present}
    assert not missing, (
        "these enum types are declared by a model and were never created by a "
        f"migration, so every insert into the column fails: {missing}"
    )
