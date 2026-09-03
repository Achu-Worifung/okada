"""Publish/subscribe fan-out for realtime updates.

Two interchangeable implementations behind one interface:

* :class:`InMemoryBroadcaster` — a per-process dict of queues. Zero dependencies,
  but only fans out within a single worker. Used when Redis is not configured
  (and in tests).
* :class:`RedisBroadcaster` — Redis pub/sub, so events published by *any* process
  (a uvicorn worker, a Celery task) reach *every* subscriber. Used whenever
  ``REDIS_URL`` is set.

The delivery-facing ``publish(delivery_id, event)`` / ``subscribe(delivery_id)``
pair is unchanged, so the delivery service and the tracking WebSocket depend on it
without knowing which implementation is live. The generic ``*_channel`` methods add
a second channel family (``rider:{user_id}``) used to deliver job offers.
"""
from __future__ import annotations

import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from app.core.redis import get_redis, redis_enabled
from app.core.tenancy import tenant_key


# Namespaced per fleet like every other Redis key. A delivery id is a UUID and
# so unguessable, but the namespace costs nothing and means a subscriber can
# never be handed another fleet's stream by a bug that mixes up an id.
def delivery_channel(delivery_id: uuid.UUID) -> str:
    return tenant_key("delivery", delivery_id)


def rider_channel(user_id: uuid.UUID) -> str:
    return tenant_key("rider", user_id)


def fleet_channel() -> str:
    """The whole fleet's live feed — every rider's position, every job event.

    No id in the key, because there is exactly one of these per tenant and
    ``tenant_key`` already makes that distinct. It is what the console board
    subscribes to: a dispatcher watching sixty riders cannot poll sixty
    positions, and cannot subscribe to sixty channels either.
    """
    return tenant_key("fleet")


class Broadcaster(ABC):
    """Fan-out interface shared by the in-memory and Redis implementations."""

    @abstractmethod
    async def publish_channel(self, channel: str, event: dict[str, Any]) -> None: ...

    @abstractmethod
    def subscribe_channel(
        self, channel: str
    ) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]: ...

    # ----- delivery-facing convenience (unchanged public API) ---------------

    async def publish(self, delivery_id: uuid.UUID, event: dict[str, Any]) -> None:
        """Deliver ``event`` to every subscriber of ``delivery_id``."""
        await self.publish_channel(delivery_channel(delivery_id), event)

    def subscribe(
        self, delivery_id: uuid.UUID
    ) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        """Yield a queue receiving this delivery's events; auto-unsubscribes."""
        return self.subscribe_channel(delivery_channel(delivery_id))


# Backwards-compatible alias: existing modules annotate with ``DeliveryBroadcaster``.
DeliveryBroadcaster = Broadcaster


class InMemoryBroadcaster(Broadcaster):
    def __init__(self) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._lock = asyncio.Lock()

    async def publish_channel(self, channel: str, event: dict[str, Any]) -> None:
        async with self._lock:
            queues = list(self._subscribers.get(channel, set()))
        for queue in queues:
            await queue.put(event)

    @asynccontextmanager
    async def subscribe_channel(
        self, channel: str
    ) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        async with self._lock:
            self._subscribers.setdefault(channel, set()).add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                subscribers = self._subscribers.get(channel)
                if subscribers:
                    subscribers.discard(queue)
                    if not subscribers:
                        self._subscribers.pop(channel, None)


class RedisBroadcaster(Broadcaster):
    async def publish_channel(self, channel: str, event: dict[str, Any]) -> None:
        await get_redis().publish(channel, json.dumps(event))

    @asynccontextmanager
    async def subscribe_channel(
        self, channel: str
    ) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        pubsub = get_redis().pubsub()
        await pubsub.subscribe(channel)

        async def _pump() -> None:
            async for message in pubsub.listen():
                if message.get("type") == "message":
                    await queue.put(json.loads(message["data"]))

        task = asyncio.create_task(_pump())
        try:
            yield queue
        finally:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()


# Process-wide singleton, chosen once from configuration.
_broadcaster: Broadcaster = RedisBroadcaster() if redis_enabled() else InMemoryBroadcaster()


def get_broadcaster() -> Broadcaster:
    """FastAPI dependency returning the shared broadcaster."""
    return _broadcaster
