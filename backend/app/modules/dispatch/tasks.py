"""Celery tasks for the dispatch pipeline.

Each task is a thin synchronous shell: it hands a coroutine to the worker's
persistent event loop via :func:`run_async`, opening a fresh DB session (committed
on success) and using the shared async Redis client. All real logic lives in
:class:`DispatchService`, so the tasks stay trivial and idempotent.
"""
from __future__ import annotations

import uuid

from app.core.celery_app import (
    celery_app,
    fan_out_per_tenant,
    run_async_for_tenant,
)
from app.core.database import SessionFactory
from app.core.redis import get_redis
from app.modules.dispatch.dispatcher import CeleryDispatcher
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.tenant_settings.runtime import load_runtime_settings


async def _with_service(coro_name: str, *args) -> None:
    async with SessionFactory() as session:
        # Dispatch tuning is operator-owned, so the worker reads the settings
        # row too rather than only ever seeing the environment it booted with.
        settings = await load_runtime_settings(session)
        service = build_dispatch_service(
            session, get_redis(), settings, CeleryDispatcher()
        )
        try:
            await getattr(service, coro_name)(*args)
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@celery_app.task(
    name="dispatch.dispatch_delivery",
    bind=True,
    max_retries=3,
    default_retry_delay=5,
    acks_late=True,
)
def dispatch_delivery(self, delivery_id: str, tenant_id: str) -> None:
    try:
        run_async_for_tenant(tenant_id, _with_service("dispatch", uuid.UUID(delivery_id)))
    except Exception as exc:  # noqa: BLE001 - transient infra errors get retried
        raise self.retry(exc=exc) from exc


@celery_app.task(
    name="dispatch.dispatch_timeout",
    bind=True,
    max_retries=3,
    default_retry_delay=5,
    acks_late=True,
)
def dispatch_timeout(self, delivery_id: str, rider_id: str, tenant_id: str) -> None:
    try:
        run_async_for_tenant(
            tenant_id,
            _with_service("handle_timeout", uuid.UUID(delivery_id), uuid.UUID(rider_id)),
        )
    except Exception as exc:  # noqa: BLE001
        raise self.retry(exc=exc) from exc


@celery_app.task(name="dispatch.reap_stale_riders")
def reap_stale_riders() -> int:
    """Beat entry point: fan out, do nothing directly.

    Rider presence lives in a per-fleet Redis GEO index, so there is no single
    set to sweep — one sweep per fleet is the only shape this job has.
    """
    return fan_out_per_tenant("dispatch.reap_stale_riders_for_tenant")


@celery_app.task(name="dispatch.reap_stale_riders_for_tenant")
def reap_stale_riders_for_tenant(tenant_id: str) -> None:
    run_async_for_tenant(tenant_id, _with_service("reap_stale_riders"))
