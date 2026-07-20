"""Redis-backed state for an in-flight dispatch.

Per delivery we track three things, none of which belong in the delivery's public
status (which stays PENDING throughout dispatch):

* ``offer:{delivery}`` — the user id of the rider currently holding an offer, with a
  TTL equal to the offer window. Claiming it is atomic so exactly one rider can win.
* ``dispatch:{delivery}:tried`` — riders already offered (declined / timed out), so we
  don't re-offer to them.
* ``dispatch:{delivery}:radius`` — the current search radius, widened between attempts.
"""
from __future__ import annotations

import json
import uuid
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from redis.asyncio import Redis


def _offer_key(delivery_id: uuid.UUID) -> str:
    return f"offer:{delivery_id}"


def _rider_offer_key(rider_id: uuid.UUID) -> str:
    return f"rider_offer:{rider_id}"


def _tried_key(delivery_id: uuid.UUID) -> str:
    return f"dispatch:{delivery_id}:tried"


def _radius_key(delivery_id: uuid.UUID) -> str:
    return f"dispatch:{delivery_id}:radius"


class OfferStore:
    def __init__(self, redis: Redis, *, state_ttl_s: int) -> None:
        self._redis = redis
        self._state_ttl = state_ttl_s  # tried/radius auto-expire after the deadline

    async def create_offer(
        self, delivery_id: uuid.UUID, rider_id: uuid.UUID, *, ttl_s: int
    ) -> None:
        await self._redis.set(_offer_key(delivery_id), str(rider_id), ex=ttl_s)

    async def get_offer(self, delivery_id: uuid.UUID) -> uuid.UUID | None:
        value = await self._redis.get(_offer_key(delivery_id))
        return uuid.UUID(value) if value else None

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

    async def clear_offer(self, delivery_id: uuid.UUID) -> None:
        await self._redis.delete(_offer_key(delivery_id))

    # ----- per-rider outstanding offer (for replay on reconnect) ------------
    #
    # Keyed by rider (not delivery) and holding the full offer payload, so a
    # rider whose ``/ws/rider`` connected a moment after dispatch can be handed
    # the offer they'd otherwise have missed. TTL matches the offer window, and
    # accept/decline/timeout clear it so a stale offer is never replayed.

    async def store_rider_offer(
        self, rider_id: uuid.UUID, event: dict[str, Any], *, ttl_s: int
    ) -> None:
        await self._redis.set(_rider_offer_key(rider_id), json.dumps(event), ex=ttl_s)

    async def get_rider_offer(self, rider_id: uuid.UUID) -> dict[str, Any] | None:
        value = await self._redis.get(_rider_offer_key(rider_id))
        return json.loads(value) if value else None

    async def clear_rider_offer(self, rider_id: uuid.UUID) -> None:
        await self._redis.delete(_rider_offer_key(rider_id))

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
        await self._redis.delete(
            _offer_key(delivery_id),
            _tried_key(delivery_id),
            _radius_key(delivery_id),
        )
