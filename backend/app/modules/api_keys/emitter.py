"""How a delivery status change reaches a partner's webhook.

Mirrors :mod:`app.modules.dispatch.dispatcher`: the service depends on a small
``WebhookEmitter`` protocol and never imports the Celery task, so there is no
import cycle. The real emitter enqueues by task *name*; a no-op is used when
Redis/Celery is absent (single-worker/dev/tests).
"""
from __future__ import annotations

import uuid
from typing import Protocol

from app.core.tenancy import active_tenant_id


class WebhookEmitter(Protocol):
    def emit(self, delivery_id: uuid.UUID, status: str) -> None: ...


class CeleryWebhookEmitter:
    """Real emitter — enqueues the delivery-webhook task by name."""

    def emit(self, delivery_id: uuid.UUID, status: str) -> None:
        from app.core.celery_app import celery_app

        # The tenant rides along with the message, like every other enqueue:
        # the worker has no request to infer it from.
        celery_app.send_task(
            "webhooks.emit_delivery",
            args=[str(delivery_id), status, str(active_tenant_id())],
        )


class NullWebhookEmitter:
    """No-op emitter used when Redis/Celery are absent."""

    def emit(self, delivery_id: uuid.UUID, status: str) -> None:
        return None
