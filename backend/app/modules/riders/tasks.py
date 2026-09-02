"""Celery task: waitlist riders who have gone dormant.

A thin synchronous shell (like the dispatch/verification tasks): it hands a
coroutine to the worker's persistent event loop, opens a fresh DB session, reads
the operator-owned settings, and lets :class:`InactiveRiderService` do the work.
Scheduled nightly by Celery beat.
"""
from __future__ import annotations

from app.core.celery_app import (
    celery_app,
    fan_out_per_tenant,
    run_async_for_tenant,
)
from app.core.database import SessionFactory
from app.core.logging import get_logger
from app.modules.notifications.factory import build_notifier
from app.modules.riders.lifecycle import InactiveRiderService
from app.modules.riders.repository import RiderRepository
from app.modules.tenant_settings.runtime import load_runtime_settings

logger = get_logger(__name__)


async def _waitlist() -> int:
    async with SessionFactory() as session:
        settings = await load_runtime_settings(session)
        service = InactiveRiderService(
            RiderRepository(session),
            settings,
            build_notifier(session, settings),
        )
        try:
            count = await service.waitlist_inactive()
            await session.commit()
            return count
        except Exception:
            await session.rollback()
            raise


@celery_app.task(name="riders.waitlist_inactive_riders", acks_late=True)
def waitlist_inactive_riders() -> int:
    """Beat entry point: fan out one run per fleet.

    A beat schedule is static and cannot iterate the tenant table, so the
    periodic job is split in two — this coordinator and the per-tenant task
    below. Running it once globally would, under row-level security, match no
    rows and report success (risk D2).
    """
    return fan_out_per_tenant("riders.waitlist_inactive_riders_for_tenant")


@celery_app.task(name="riders.waitlist_inactive_riders_for_tenant", acks_late=True)
def waitlist_inactive_riders_for_tenant(tenant_id: str) -> int:
    """Waitlist riders who haven't come online within the inactivity window,
    freeing their region spots for active riders."""
    count = run_async_for_tenant(tenant_id, _waitlist())
    logger.info("inactive_rider_sweep_complete", waitlisted=count)
    return count
