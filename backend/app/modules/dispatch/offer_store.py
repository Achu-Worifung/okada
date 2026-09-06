"""Redis-backed state for an in-flight dispatch.

Per delivery we track three things, none of which belong in the delivery's public
status (which stays PENDING throughout dispatch):

* ``offer:{delivery}`` — the user id of the rider currently holding an offer, with a
  TTL equal to the offer window. Claiming it is atomic so exactly one rider can win.
* ``dispatch:{delivery}:tried`` — riders already offered (declined / timed out), so we
  don't re-offer to them.
* ``dispatch:{delivery}:radius`` — the current search radius, widened between attempts.

A fourth key, ``rider_offer:{rider}``, is the reverse index: the full offer payload
currently outstanding *for a given rider*, keyed by rider rather than delivery. It
exists purely so `WS /ws/rider` can replay an in-flight offer to a rider who connects
(or reconnects) after dispatch already published it — otherwise a rider who was
offline for even a moment misses the offer until the next dispatch attempt.
"""
from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

from app.core.tenancy import tenant_key

if TYPE_CHECKING:
    from redis.asyncio import Redis


# Every key is namespaced to the active fleet. Redis has no row-level security,
# so an un-namespaced key is one fleet's live dispatch state readable — and
# claimable — through another fleet's session.


def _offer_key(delivery_id: uuid.UUID) -> str:
    return tenant_key("offer", delivery_id)


def _tried_key(delivery_id: uuid.UUID) -> str:
    return tenant_key("dispatch", delivery_id, "tried")


def _radius_key(delivery_id: uuid.UUID) -> str:
    return tenant_key("dispatch", delivery_id, "radius")


def _rider_offer_key(rider_id: uuid.UUID) -> str:
    return tenant_key("rider_offer", rider_id)


class OfferStore:
    def __init__(self, redis: Redis, *, state_ttl_s: int) -> None:
        self._redis = redis
        self._state_ttl = state_ttl_s  # tried/radius auto-expire after the deadline

    async def create_offer(
        self,
        delivery_id: uuid.UUID,
        rider_id: uuid.UUID,
        *,
        ttl_s: int,
        event: dict[str, Any] | None = None,
    ) -> None:
        await self._redis.set(_offer_key(delivery_id), str(rider_id), ex=ttl_s)
        if event is not None:
            await self._redis.set(_rider_offer_key(rider_id), json.dumps(event), ex=ttl_s)

    async def get_offer(self, delivery_id: uuid.UUID) -> uuid.UUID | None:
        value = await self._redis.get(_offer_key(delivery_id))
        return uuid.UUID(value) if value else None

    async def get_rider_offer(self, rider_id: uuid.UUID) -> dict[str, Any] | None:
        """The offer event currently outstanding for this rider, if any.

        Used to replay an in-flight offer to a rider connecting to `/ws/rider`.
        """
        value = await self._redis.get(_rider_offer_key(rider_id))
        return json.loads(value) if value else None

    async def get_rider_offer_ttl_ms(self, rider_id: uuid.UUID) -> int:
        """Milliseconds left on this rider's outstanding-offer key.

        Negative when the key is missing (Redis returns -2) or has no expiry
        (-1) — callers treat any non-positive value as "no live offer". Lets a
        request-driven fetch report the *remaining* accept window instead of a
        fresh one.
        """
        return await self._redis.pttl(_rider_offer_key(rider_id))

    async def clear_rider_offer(self, rider_id: uuid.UUID) -> None:
        await self._redis.delete(_rider_offer_key(rider_id))

    async def claim_offer(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> bool:
        """Atomically consume the offer for ``rider_id``; True if this caller won.

        Uses an optimistic WATCH/MULTI transaction so a rider can never delete an
        offer that belongs to someone else, and a double-submit yields exactly one
        winner.
        """
        from redis.exceptions import WatchError

        key = _offer_key(delivery_id)
        want = str(rider_id)
        async with self._redis.pipeline() as pipe:
            while True:
                try:
                    await pipe.watch(key)
                    current = await pipe.get(key)
                    if current != want:
                        await pipe.unwatch()
                        return False
                    pipe.multi()
                    pipe.delete(key)
                    await pipe.execute()
                    return True
                except WatchError:
                    continue  # another writer touched the key — retry

    async def clear_offer(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID | None = None
    ) -> None:
        keys = [_offer_key(delivery_id)]
        if rider_id is not None:
            keys.append(_rider_offer_key(rider_id))
        await self._redis.delete(*keys)

    async def add_tried(self, delivery_id: uuid.UUID, rider_id: uuid.UUID) -> None:
        key = _tried_key(delivery_id)
        await self._redis.sadd(key, str(rider_id))
        await self._redis.expire(key, self._state_ttl)

    async def get_tried(self, delivery_id: uuid.UUID) -> set[uuid.UUID]:
        members = await self._redis.smembers(_tried_key(delivery_id))
        out: set[uuid.UUID] = set()
        for m in members:
            try:
                out.add(uuid.UUID(m))
            except ValueError:
                continue
        return out

    async def get_radius(self, delivery_id: uuid.UUID) -> float | None:
        value = await self._redis.get(_radius_key(delivery_id))
        return float(value) if value else None

    async def set_radius(self, delivery_id: uuid.UUID, radius_km: float) -> None:
        await self._redis.set(_radius_key(delivery_id), radius_km, ex=self._state_ttl)

    async def cleanup(self, delivery_id: uuid.UUID) -> None:
        rider_id = await self.get_offer(delivery_id)
        keys = [_offer_key(delivery_id), _tried_key(delivery_id), _radius_key(delivery_id)]
        if rider_id is not None:
            keys.append(_rider_offer_key(rider_id))
        await self._redis.delete(*keys)
