"""In-process publish/subscribe used to stream delivery updates over WebSockets.

A single broadcaster fans delivery events out to all subscribers of a given
delivery id. The interface is deliberately tiny (``subscribe`` / ``publish``) so
it can later be backed by Redis pub/sub without touching the services or the
WebSocket endpoint that depend on it.
"""
from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any


class DeliveryBroadcaster:
    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, delivery_id: uuid.UUID, event: dict[str, Any]) -> None:
        """Deliver ``event`` to every current subscriber of ``delivery_id``."""
        async with self._lock:
            queues = list(self._subscribers.get(delivery_id, set()))
        for queue in queues:
            await queue.put(event)

    @asynccontextmanager
    async def subscribe(self, delivery_id: uuid.UUID) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        """Yield a queue receiving this delivery's events; auto-unsubscribes."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        async with self._lock:
            self._subscribers.setdefault(delivery_id, set()).add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                subscribers = self._subscribers.get(delivery_id)
                if subscribers:
                    subscribers.discard(queue)
                    if not subscribers:
                        self._subscribers.pop(delivery_id, None)


# Process-wide singleton (one event loop per worker).
broadcaster = DeliveryBroadcaster()


def get_broadcaster() -> DeliveryBroadcaster:
    """FastAPI dependency returning the shared broadcaster."""
    return broadcaster
