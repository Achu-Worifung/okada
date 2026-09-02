"""Celery task that delivers an outbound webhook to a partner.

A thin synchronous shell (like the dispatch tasks): it hands a coroutine to the
worker's persistent event loop, opens a fresh DB session, and retries on failure
so a partner's transient downtime doesn't drop the event.
"""
from __future__ import annotations

import uuid

import httpx

from app.core.celery_app import celery_app, run_async_for_tenant
from app.core.config import get_settings
from app.core.database import SessionFactory
from app.core.logging import get_logger
from app.modules.api_keys import webhooks
from app.modules.api_keys.repository import ApiKeyRepository
from app.modules.deliveries.repository import DeliveryRepository
from app.modules.deliveries.schemas import DeliveryRead
from app.modules.tenant_settings.runtime import load_runtime_settings

logger = get_logger(__name__)

# Bound at import because Celery reads it off the decorator — the one webhook
# knob that stays in config, since a stored value could not take effect until
# the worker restarted.
_settings = get_settings()


async def _emit(delivery_id: uuid.UUID, status: str) -> None:
    async with SessionFactory() as session:
        # The timeout is operator-tunable, so read it from the settings row —
        # unlike ``max_retries`` below, which Celery binds at import.
        settings = await load_runtime_settings(session)
        delivery = await DeliveryRepository(session).get_with_events(delivery_id)
        if delivery is None:
            return
        api_key = await ApiKeyRepository(session).get_active_webhook_for_user(
            delivery.sender_id
        )
        # Not a partner delivery (or no webhook configured) — nothing to send.
        if api_key is None or not api_key.webhook_url or not api_key.webhook_secret:
            return
        event = webhooks.build_event(DeliveryRead.model_validate(delivery), status)
        async with httpx.AsyncClient(timeout=settings.webhook_timeout_s) as client:
            await webhooks.send(
                url=api_key.webhook_url,
                event=event,
                secret=api_key.webhook_secret,
                client=client,
            )
        logger.info(
            "partner_webhook_sent", delivery_id=str(delivery_id), status=status
        )


@celery_app.task(
    name="webhooks.emit_delivery",
    bind=True,
    max_retries=_settings.webhook_max_retries,
    default_retry_delay=10,
    acks_late=True,
)
def emit_delivery_webhook(self, delivery_id: str, status: str, tenant_id: str) -> None:
    try:
        run_async_for_tenant(tenant_id, _emit(uuid.UUID(delivery_id), status))
    except Exception as exc:  # noqa: BLE001 - partner downtime / transient errors get retried
        raise self.retry(exc=exc) from exc
