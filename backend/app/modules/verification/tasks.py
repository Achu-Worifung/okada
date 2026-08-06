"""Celery task: remind riders whose verification documents are expiring.

A thin synchronous shell (like the dispatch/webhook tasks): it hands a coroutine
to the worker's persistent event loop, opens a fresh DB session, and lets the
verification service do the work. Scheduled daily by Celery beat.
"""
from __future__ import annotations

from app.core.celery_app import celery_app, run_async
from app.core.database import SessionFactory
from app.core.logging import get_logger
from app.core.storage import build_file_storage
from app.modules.notifications.factory import build_notifier
from app.modules.platform.runtime import load_runtime_settings
from app.modules.verification.repository import RiderDocumentRepository
from app.modules.verification.service import VerificationService

logger = get_logger(__name__)


async def _remind() -> int:
    async with SessionFactory() as session:
        settings = await load_runtime_settings(session)
        service = VerificationService(
            RiderDocumentRepository(session),
            build_file_storage(settings),
            settings,
        )
        notifier = build_notifier(session, settings)
        try:
            sent = await service.remind_expiring_documents(notifier)
            await session.commit()
            return sent
        except Exception:
            await session.rollback()
            raise


@celery_app.task(name="verification.remind_expiring_documents", acks_late=True)
def remind_expiring_documents() -> int:
    """Notify riders of documents expiring within the reminder window."""
    sent = run_async(_remind())
    logger.info("document_expiry_reminders_sent", count=sent)
    return sent
