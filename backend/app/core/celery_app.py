"""Celery application and the async bridge used by every task.

The rest of the codebase is async (asyncpg, async SQLAlchemy, async Redis). Rather
than duplicate a synchronous data-access layer for the worker, each worker process
keeps **one long-lived event loop** and runs coroutines on it via :func:`run_async`.
Because the loop is persistent, the module-level async engine and Redis client bind
to it once and are reused across tasks — no "attached to a different loop" errors.
"""
from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

from celery import Celery
from celery.schedules import crontab
from celery.signals import worker_process_init, worker_process_shutdown

from app.core.config import get_settings
from app.core.tenancy import bind_tenant

_settings = get_settings()

def run_async_for_tenant(tenant_id: str, coro: Coroutine[Any, Any, Any]) -> Any:
    """Run a task's coroutine bound to one fleet.

    Every task takes its tenant explicitly. Nothing here can infer it: a worker
    has no request, no token and no subdomain, so a task that does not receive a
    tenant does not have one.

    Getting this wrong is quiet rather than loud, which is why it is a separate
    entry point rather than a convention. With row-level security on and no
    tenant bound, a task's queries match nothing at all and it returns
    successfully having done no work — the dormant-rider sweep stops sweeping,
    outbound webhooks stop firing, and no alert anywhere goes off (risk D2).
    """
    import uuid as _uuid

    async def _scoped() -> Any:
        # Inside the coroutine, so the value lands in the task's own context on
        # the worker's shared event loop rather than leaking to its neighbours.
        bind_tenant(_uuid.UUID(str(tenant_id)))
        return await coro

    return run_async(_scoped())


def fan_out_per_tenant(task_name: str) -> int:
    """Enqueue one copy of a periodic task per active fleet.

    Beat schedules are static — they cannot iterate a table — so a periodic job
    in a multi-tenant system is really two jobs: this coordinator, which reads
    the tenant list, and the real task, which runs against exactly one fleet.

    Returns how many were enqueued, so the beat log says something useful.
    """
    from app.core.database import SessionFactory
    from app.core.tenancy import bypass_tenant_scope
    from app.modules.tenants.repository import TenantRepository

    async def _tenants() -> list[str]:
        async with SessionFactory() as session:
            # Reading the tenant list is the one query that is legitimately
            # cross-tenant: it is what decides which tenants exist at all.
            with bypass_tenant_scope():
                return [str(t.id) for t in await TenantRepository(session).list_active()]

    tenant_ids = run_async(_tenants())
    for tenant_id in tenant_ids:
        celery_app.send_task(task_name, args=[tenant_id])
    return len(tenant_ids)


celery_app = Celery(
    "soma",
    broker=_settings.celery_broker_url,
    backend=_settings.celery_result_backend,
    include=[
        "app.modules.dispatch.tasks",
        "app.modules.api_keys.tasks",
        "app.modules.verification.tasks",
        "app.modules.riders.tasks",
        "app.modules.demand.tasks",
        "app.modules.billing.tasks",
    ],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,             # re-deliver if a worker dies mid-task
    worker_prefetch_multiplier=1,    # fair dispatch — tasks are latency-sensitive
    task_track_started=True,
    beat_schedule={
        "reap-stale-riders": {
            "task": "dispatch.reap_stale_riders",
            "schedule": 30.0,  # seconds
        },
        # Once a day, nudge riders whose licence/insurance/ID is within the
        # renewal window (07:00 UTC — morning in Ghana, before the day's rides).
        "remind-expiring-documents": {
            "task": "verification.remind_expiring_documents",
            "schedule": crontab(hour=7, minute=0),
        },
        # Nightly, waitlist riders who haven't come online in a long time so
        # their region spot opens up for an active rider (03:00 UTC — the quiet
        # small hours, off the day's dispatch path).
        "waitlist-inactive-riders": {
            "task": "riders.waitlist_inactive_riders",
            "schedule": crontab(hour=3, minute=0),
        },
        # Nightly, rebuild the demand heatmap riders navigate by from the last
        # few weeks of bookings (02:30 UTC — quiet hours, and clear of the
        # inactive-rider sweep half an hour later).
        "rebuild-demand-cells": {
            "task": "demand.rebuild_demand_cells",
            "schedule": crontab(hour=2, minute=30),
        },
        # Nightly, roll each fleet's metered usage onto its open invoice and
        # issue the previous period once it has closed (01:15 UTC — after
        # midnight has certainly passed in Ghana, and clear of the other
        # sweeps).
        "roll-up-invoices": {
            "task": "billing.roll_up_invoices",
            "schedule": crontab(hour=1, minute=15),
        },
    },
)

# ----- per-worker event loop -------------------------------------------------

_loop: asyncio.AbstractEventLoop | None = None


@worker_process_init.connect
def _init_worker_loop(**_: Any) -> None:
    """Give each worker process its own event loop (created once, reused)."""
    global _loop
    _loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_loop)


@worker_process_shutdown.connect
def _close_worker_loop(**_: Any) -> None:
    global _loop
    if _loop is not None:
        _loop.close()
        _loop = None


def run_async[T](coro: Coroutine[Any, Any, T]) -> T:
    """Run a coroutine to completion on this process's persistent event loop."""
    global _loop
    if _loop is None:
        # Outside a Celery worker (e.g. eager mode in tests) — make one on demand.
        _loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_loop)
    return _loop.run_until_complete(coro)
