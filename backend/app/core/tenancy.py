"""Which fleet a unit of work belongs to.

Every operational row in this database belongs to exactly one tenant — one
licensed Ghanaian fleet — and a row that leaked between two competing fleets
would end the company. That makes tenancy the one thing in the codebase worth
enforcing in more than one place.

Two layers do it, and this module is the first:

**Here (application).** ``tenant_id`` is stamped onto every insert by a *column
default* that reads the context variable below. No repository, service or route
takes a tenant argument, and none has to remember to. The mixin is the whole
integration surface: a model becomes tenant-scoped by inheriting it.

**PostgreSQL row-level security (Slice 3).** The real guarantee. A policy of
``USING (tenant_id = current_setting('app.tenant_id')::uuid)`` on every table
means a bug in this layer returns *zero rows* rather than another fleet's rows.

The layers are deliberately independent. This one is convenient and easy to get
subtly wrong; that one is inconvenient and hard to get wrong.

**On the default tenant.** Until tenant resolution exists (Slice 3), an unset
context resolves to :data:`DEFAULT_TENANT_ID` — the single fleet every existing
row was backfilled onto. That fallback is a migration aid with a limited life:
once resolution lands, a missing tenant becomes an error, because a background
task running with no tenant set under RLS would otherwise read zero rows and
report success having done nothing (risk D2 — the failure that does not look
like one).
"""
from __future__ import annotations

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import ForeignKey, Uuid, event, text
from sqlalchemy.orm import Mapped, Session, mapped_column, with_loader_criteria

#: The fleet that owns every row written before multi-tenancy existed.
#:
#: A fixed, well-known UUID rather than a generated one, so the migration that
#: seeds it, the fixture that seeds it in tests, and the fallback below all name
#: the same tenant without passing a value between them.
DEFAULT_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000010")
DEFAULT_TENANT_SLUG = "okadadrop"

class TenantContextMissing(RuntimeError):
    """Raised when code that must know its tenant was not told one."""


#: The tenant this request, task or session belongs to.
#:
#: A ``ContextVar`` rather than a global because the API is async: one process
#: interleaves many requests, and a module-level variable would hand one fleet's
#: id to another fleet's query. Context variables are copied into each asyncio
#: task, so a value set by middleware is visible to that request's handler and
#: to nothing else.
current_tenant_id: ContextVar[uuid.UUID | None] = ContextVar(
    "current_tenant_id", default=None
)


def active_tenant_id() -> uuid.UUID:
    """The tenant this unit of work reads and writes."""
    return current_tenant_id.get() or DEFAULT_TENANT_ID


def require_tenant_id() -> uuid.UUID:
    """The active tenant, or an error if nothing set one.

    The strict counterpart to :func:`active_tenant_id`, for code that runs
    outside a request — Celery tasks, chiefly. There, falling back to the
    founding tenant would be worse than failing: with row-level security on, a
    task that quietly adopts the wrong tenant matches no rows and **reports
    success having done nothing**. The dormant-rider sweep stops sweeping,
    webhooks stop firing, and nothing errors (risk D2).

    A loud failure is recoverable. A silent no-op is discovered months later by
    a customer.
    """
    tenant_id = current_tenant_id.get()
    if tenant_id is None:
        raise TenantContextMissing(
            "No tenant is bound to this unit of work. Background tasks must be "
            "given an explicit tenant_id — see the beat fan-out in "
            "app.core.celery_app."
        )
    return tenant_id


def tenant_key(*parts: object) -> str:
    """A Redis key namespaced to the active fleet.

    **Row-level security protects PostgreSQL and nothing else.** Live offers and
    rider positions live in Redis, which has no policies and no notion of a
    tenant, so one fleet's rider coordinates would be readable through another
    fleet's session on a shared key. Every key this application writes goes
    through here (risk D1).
    """
    return ":".join(("t", str(active_tenant_id()), *(str(p) for p in parts)))


def bind_tenant(tenant_id: uuid.UUID) -> None:
    """Attach this request, task or connection to a fleet.

    Called by whatever established *who* the caller is — a token's ``tid``, an
    API key's owner, a delivery's tracking link — and always at that same
    moment, so authentication and tenancy cannot come apart. It is not reset:
    the context variable is scoped to the request's own asyncio task and dies
    with it.
    """
    current_tenant_id.set(tenant_id)


class TenantScoped:
    """Mixin marking a model as belonging to one fleet.

    Ordered before the other mixins on a model so ``tenant_id`` reads first in
    the class body, which is also where it belongs conceptually: it is the
    column that decides whether a row is visible at all.

    ``ondelete="RESTRICT"``: deleting a tenant must never silently take a
    fleet's operational history with it. Removing a churned tenant's data is a
    deliberate, audited, ordered operation we owe them contractually (risk D11)
    — not something a stray ``DELETE`` should be able to trigger as a side
    effect.
    """

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        default=active_tenant_id,
        index=True,
        nullable=False,
    )


# --------------------------------------------------------------- enforcement ---

#: Set inside :func:`bypass_tenant_scope`. Never set anywhere else.
_scope_bypassed: ContextVar[bool] = ContextVar("tenant_scope_bypassed", default=False)


@contextmanager
def bypass_tenant_scope() -> Iterator[None]:
    """Read across every tenant, deliberately and visibly.

    Three callers legitimately need this: our own tenant-operations console, the
    Celery beat fan-out that has to enumerate tenants before it can run per
    tenant, and tenant provisioning. Everything else asking for it is a bug.

    It is a context manager rather than a flag or a keyword argument so the
    widening is bounded by a block you can see, and so ``grep`` finds every
    place that crosses the boundary. Note that it lifts **only** the application
    filter below — PostgreSQL row-level security is unaffected, and a query
    inside this block still sees only the tenant whose id is bound to the
    transaction. Crossing tenants for real means also being a role that RLS
    permits it for.
    """
    token = _scope_bypassed.set(True)
    try:
        yield
    finally:
        _scope_bypassed.reset(token)


@event.listens_for(Session, "do_orm_execute")
def _apply_tenant_filter(orm_execute_state: object) -> None:
    """Narrow every ORM read to the active tenant.

    Layer one of two. Repositories and services never write ``WHERE tenant_id``
    and never take a tenant argument; this adds the predicate to every SELECT
    against a :class:`TenantScoped` model instead, so a forgotten filter is not
    something a reviewer has to catch.

    It is registered on the ORM rather than in a base repository because the
    codebase issues plenty of selects that never touch a repository, and a
    protection that covers most paths is the kind that reads as safe and is not.

    This is also the *only* layer the SQLite test suite can exercise, since
    SQLite has neither GUCs nor row-level security — which is precisely why it
    is not trusted on its own in production.
    """
    state = orm_execute_state
    if not state.is_select or state.is_column_load or state.is_relationship_load:  # type: ignore[attr-defined]
        return
    if _scope_bypassed.get():
        return
    # Resolved *outside* the lambda deliberately. SQLAlchemy caches compiled
    # lambda criteria and extracts bound values without executing the body, so a
    # function call in there is refused outright — and if it were not, the first
    # tenant to run the query would have their id baked into the cached
    # statement and served to everyone after them.
    tenant_id = active_tenant_id()
    state.statement = state.statement.options(  # type: ignore[attr-defined]
        with_loader_criteria(
            TenantScoped,
            lambda cls: cls.tenant_id == tenant_id,
            include_aliases=True,
        )
    )


@event.listens_for(Session, "after_begin")
def _bind_tenant_to_transaction(
    session: object, transaction: object, connection: object
) -> None:
    """Tell PostgreSQL which tenant this transaction belongs to.

    Layer two's other half: the row-level-security policies added in ``0043``
    compare ``tenant_id`` against ``app.tenant_id``, and this is what sets it.

    **``set_config(..., true)``, never ``SET``.** The third argument makes the
    value transaction-local. A session-level ``SET`` would persist on the
    connection after it returns to the pool, so with PgBouncer in transaction
    mode the *next* request — quite possibly another fleet's — would inherit
    this tenant's id and read its rows. That is risk D3, and it is the kind of
    bug that only appears under connection reuse, which is to say in production
    and not in tests.

    Bound to the ``after_begin`` event rather than to
    :func:`app.core.database.get_session` on purpose. The test suite replaces
    that dependency wholesale with its own session factory, so anything written
    there would be bypassed by every test — the isolation suite would pass while
    proving nothing. An event fires for any session, however it was constructed.

    A no-op on SQLite, which has no GUCs. The application filter above is what
    the offline suite tests.
    """
    if connection.dialect.name != "postgresql":  # type: ignore[attr-defined]
        return
    connection.execute(  # type: ignore[attr-defined]
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(active_tenant_id())},
    )


async def rebind_transaction_tenant(session: object, tenant_id: uuid.UUID) -> None:
    """Re-point row-level security mid-transaction, after a late ``bind_tenant``.

    :func:`_bind_tenant_to_transaction` sets ``app.tenant_id`` once, when the
    transaction opens — to whatever tenant was active *then*. Any code that
    resolves its real tenant only after the first query has run (login naming a
    fleet by slug; provisioning creating a brand-new tenant) has changed the
    context var but not the GUC, so an insert or a policied read against the new
    tenant is still judged against the old one. This closes that gap: call it
    immediately after ``bind_tenant`` in those paths.

    ``set_config(..., true)`` keeps the value transaction-local, so it still
    reverts on commit or rollback and nothing leaks onto the pooled connection
    (D3). A no-op off PostgreSQL, matching :func:`_bind_tenant_to_transaction`.
    """
    if session.get_bind().dialect.name != "postgresql":  # type: ignore[attr-defined]
        return
    await session.execute(  # type: ignore[attr-defined]
        text("SELECT set_config('app.tenant_id', :tenant_id, true)"),
        {"tenant_id": str(tenant_id)},
    )


#: The tenant-scoped tables **as they were named when tenancy shipped**.
#:
#: Frozen. Migrations ``0040``–``0043`` iterate this, and they run before any
#: later rename — so on a fresh database, at the point ``0040`` executes, these
#: are the names the tables actually have. Updating it to match a table renamed
#: in ``0044`` would make ``0040`` add a column to something that does not exist
#: yet, which is precisely the failure a migration must never be able to
#: develop over time.
#:
#: Renaming a table carries its indexes, constraints and row-level-security
#: policies with it, so nothing after ``0043`` needs to re-apply anything.
#: Compare with :data:`TENANT_TABLES`, which tracks the *current* names.
LEGACY_TENANT_TABLES: tuple[str, ...] = (
    "announcements",
    "api_keys",
    "call_events",
    "call_sessions",
    "deliveries",
    "delivery_events",
    "delivery_stops",
    "demand_cells",
    "developer_accounts",
    "device_tokens",
    "email_verifications",
    "notifications",
    "payment_methods",
    "payments",
    "platform_settings",
    "platform_settings_audit",
    "regions",
    "rider_disputes",
    "rider_documents",
    "rider_moderation_log",
    "rider_shifts",
    "riders",
    "saved_places",
    "users",
)

#: Every table that belongs to one fleet, under its current name.
#:
#: The living counterpart to :data:`LEGACY_TENANT_TABLES`: this one is updated
#: whenever a tenant-scoped table is added or renamed, and it is what the schema
#: guard in ``tests/test_tenancy.py`` compares the models against. That test is
#: what keeps the two honest — it fails if a model exists that this list does not
#: know about, which is the drift that would leave a table with no policy
#: protecting it.
#: Tenant-scoped tables added *after* the tenancy migrations, each by the
#: migration that created it — so they arrive already carrying a ``tenant_id``
#: and a policy, and never need the nullable/backfill/constrain dance.
_TABLES_ADDED_SINCE: tuple[str, ...] = (
    "fleet_sessions",  # 0046
    "usage_events",  # 0049
    "geocode_cache",  # 0049
    "invoices",  # 0050
    "payments_received",  # 0050
)

TENANT_TABLES: tuple[str, ...] = tuple(
    {
        "platform_settings": "tenant_settings",
        "platform_settings_audit": "tenant_settings_audit",
        "developer_accounts": "fleet_users",
    }.get(table, table)
    for table in LEGACY_TENANT_TABLES
) + _TABLES_ADDED_SINCE

#: Tables that are deliberately *not* tenant-scoped, because they are what
#: everything else is scoped to. Kept beside the list above so the two are read
#: together, and asserted by the same test.
GLOBAL_TABLES: frozenset[str] = frozenset(
    {
        "tenants",
        "plans",
        # Records our own staff crossing *between* fleets, so filing it under
        # one of them would be incoherent — and a fleet must be able to read
        # who looked at its data without being able to hide it.
        "impersonation_sessions",
        "alembic_version",
    }
)

#: Tenant-scoped tables that nonetheless carry **no** row-level-security policy.
#:
#: Both are credential-lookup tables, and both are read at a moment when the
#: tenant is by definition not yet known: an API key is found by hashing the
#: bearer token the caller presented, and an email-verification link is spent by
#: a browser with no session at all. Under a policy they would match zero rows
#: and authentication would simply stop working for any fleet but the founding
#: one — the lookup that tells you the tenant cannot itself require the tenant.
#:
#: They keep ``tenant_id`` and the application filter above, so ordinary
#: listings (a fleet reading its own keys) stay scoped. What is given up is
#: narrow and deliberate: a bug in *this* layer could read another fleet's key
#: metadata — label, prefix, webhook URL, last-used stamp — but never its
#: deliveries, riders, customers or money. No secret is exposed either way,
#: since only hashes are stored.
#:
#: The alternative designs were considered and rejected as worse: a sentinel GUC
#: that unlocks every table is a far larger blast radius for the same problem,
#: and ``SECURITY DEFINER`` resolver functions are more machinery than two
#: credential tables justify today. If this list ever needs a third entry,
#: that is the signal to revisit it.
RLS_EXEMPT_TABLES: frozenset[str] = frozenset({"api_keys", "email_verifications"})

#: The tables that get a policy, under their current names.
RLS_TABLES: tuple[str, ...] = tuple(
    t for t in TENANT_TABLES if t not in RLS_EXEMPT_TABLES
)

#: The same set under the names ``0043`` created the policies with. A rename
#: carries a policy along with the table, so these are two spellings of one set
#: of protected tables — not two sets.
LEGACY_RLS_TABLES: tuple[str, ...] = tuple(
    t for t in LEGACY_TENANT_TABLES if t not in RLS_EXEMPT_TABLES
)
