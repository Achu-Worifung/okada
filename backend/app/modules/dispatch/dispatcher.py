"""How the dispatch service schedules further work.

The service never imports Celery tasks directly (that would be a cycle: tasks →
service → tasks). Instead it depends on this small ``Dispatcher`` protocol. The
Celery implementation enqueues by task *name* via ``send_task``, so there is no
import edge back to the task module. Tests pass a recording fake.
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Protocol


class Dispatcher(Protocol):
    def enqueue_dispatch(
        self,
        delivery_id: uuid.UUID,
        *,
        countdown: float = 0,
        eta: datetime | None = None,
    ) -> None: ...

    def schedule_timeout(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, *, countdown: float
    ) -> None: ...


class CeleryDispatcher:
    """Real dispatcher — enqueues Celery tasks by name (no import of the tasks)."""

    def enqueue_dispatch(
        self,
        delivery_id: uuid.UUID,
        *,
        countdown: float = 0,
        eta: datetime | None = None,
    ) -> None:
        from app.core.celery_app import celery_app

        celery_app.send_task(
            "dispatch.dispatch_delivery",
            args=[str(delivery_id)],
            countdown=countdown or None,
            eta=eta,
        )

    def schedule_timeout(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, *, countdown: float
    ) -> None:
        from app.core.celery_app import celery_app

        celery_app.send_task(
            "dispatch.dispatch_timeout",
            args=[str(delivery_id), str(rider_id)],
            countdown=countdown,
        )


class NullDispatcher:
    """No-op dispatcher used when Redis/Celery are absent (single-worker/dev/tests)."""

    def enqueue_dispatch(
        self,
        delivery_id: uuid.UUID,
        *,
        countdown: float = 0,
        eta: datetime | None = None,
    ) -> None:
        return None

    def schedule_timeout(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, *, countdown: float
    ) -> None:
        return None
