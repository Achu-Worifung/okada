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
from contextvars import ContextVar

from sqlalchemy import ForeignKey, Uuid
from sqlalchemy.orm import Mapped, mapped_column

#: The fleet that owns every row written before multi-tenancy existed.
#:
#: A fixed, well-known UUID rather than a generated one, so the migration that
#: seeds it, the fixture that seeds it in tests, and the fallback below all name
#: the same tenant without passing a value between them. Same trick as
#: ``SETTINGS_ID`` in :mod:`app.modules.platform.models`.
DEFAULT_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000010")
DEFAULT_TENANT_SLUG = "okadadrop"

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
    """The tenant to stamp on a row being written now."""
    return current_tenant_id.get() or DEFAULT_TENANT_ID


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


#: Every table that belongs to one fleet.
#:
#: Stated here rather than reflected from ``Base.metadata`` because the
#: tenancy migrations need it, and a migration that derives its table list from
#: the models silently changes meaning the next time someone adds or removes a
#: model — which is exactly the property a migration must not have. This tuple
#: is a snapshot: it is appended to when a new tenant-scoped table ships, and
#: never rewritten to match a model that has already been migrated.
#:
#: ``tests/test_tenancy.py`` is what keeps it honest. It fails if a model exists
#: that this list does not know about, so the two cannot drift apart quietly —
#: which is the failure that would leave a table with no policy protecting it.
TENANT_TABLES: tuple[str, ...] = (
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

#: Tables that are deliberately *not* tenant-scoped, because they are what
#: everything else is scoped to. Kept beside the list above so the two are read
#: together, and asserted by the same test.
GLOBAL_TABLES: frozenset[str] = frozenset({"tenants", "plans", "alembic_version"})
