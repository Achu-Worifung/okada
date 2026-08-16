"""Celery task: rebuild the demand cells from booking history.

The same thin synchronous shell as the other module tasks — hand a coroutine to
the worker's persistent event loop, open a fresh session, commit or roll back.
Scheduled nightly by Celery beat.
"""
from __future__ import annotations

from app.core.celery_app import celery_app, run_async
from app.core.config import get_settings
from app.core.database import SessionFactory
from app.core.logging import get_logger
from app.modules.demand.repository import DemandCellRepository, DemandSampleRepository
from app.modules.demand.service import DemandAggregator

logger = get_logger(__name__)


async def _rebuild() -> int:
    async with SessionFactory() as session:
        aggregator = DemandAggregator(
            DemandSampleRepository(session),
            DemandCellRepository(session),
            get_settings(),
        )
        try:
            count = await aggregator.rebuild()
            await session.commit()
            return count
        except Exception:
            # The rebuild empties the table before refilling it, so a partial
            # failure that committed would leave riders with no heatmap at all.
            await session.rollback()
            raise


@celery_app.task(name="demand.rebuild_demand_cells", acks_late=True)
def rebuild_demand_cells() -> int:
    """Recompute where and when deliveries come from, for the rider heatmap."""
    count = run_async(_rebuild())
    logger.info("demand_rebuild_complete", cells=count)
    return count
