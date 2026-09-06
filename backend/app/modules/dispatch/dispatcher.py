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

from app.core.tenancy import active_tenant_id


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

        # The tenant travels with the message. A worker has no request to
        # infer it from, and a task that guesses would read the wrong fleet's
        # rows — or, under row-level security, none at all.
        celery_app.send_task(
            "dispatch.dispatch_delivery",
            args=[str(delivery_id), str(active_tenant_id())],
            countdown=countdown or None,
            eta=eta,
        )

    def schedule_timeout(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, *, countdown: float
    ) -> None:
        from app.core.celery_app import celery_app

        celery_app.send_task(
            "dispatch.dispatch_timeout",
            args=[str(delivery_id), str(rider_id), str(active_tenant_id())],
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


class DispatchState(Protocol):
    """The pipeline's short-lived memory of a job, as the delivery side sees it.

    Only ``cleanup`` — the delivery service has no business reading offers, and
    exactly one reason to clear them: a job going back into the pool must not
    inherit a tried-set saying every nearby rider has already refused it, or it
    will sit in PENDING until it expires.
    :class:`~app.modules.dispatch.offer_store.OfferStore` satisfies this as it
    stands, so nothing was added to it.

    Passed in by the caller rather than wired into the service, because the one
    caller — the console's unassign — already resolves an offer store through
    FastAPI, and a second construction path would be one the test suite could
    not substitute a fake Redis into.
    """

    async def cleanup(self, delivery_id: uuid.UUID) -> None: ...
