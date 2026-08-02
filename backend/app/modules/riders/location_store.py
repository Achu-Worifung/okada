"""Live rider positions and presence, backed by Redis GEO.

Driver location is high-write and ephemeral, so it lives in Redis rather than
Postgres (no PostGIS). Two structures per rider (keyed by the rider's *user id*,
which is also the delivery's ``rider_id`` and the WS channel key):

* a single GEO set ``riders:geo`` (a sorted set) holding everyone's coordinates;
* a presence key ``rider:{user_id}:online`` with a short TTL, refreshed on every
  heartbeat. A rider only counts as available while that key is alive, so a rider
  whose app dies simply ages out. Stale members linger in the GEO set until the
  reaper (or the next filtered query) drops them.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from redis.asyncio import Redis

GEO_KEY = "riders:geo"
_AVG_SPEED_KMH = 25.0  # rough okada speed for ETA estimates


def _presence_key(user_id: uuid.UUID) -> str:
    return f"rider:{user_id}:online"


def eta_minutes_from_km(distance_km: float) -> int:
    """Rough ETA from a distance, at the flat okada average speed.

    Used as-is where only straight-line distance is available, and as the
    fallback when a real routing provider can't be reached.
    """
    return max(1, round(distance_km / _AVG_SPEED_KMH * 60))


@dataclass(slots=True)
class NearbyRider:
    user_id: uuid.UUID
    lat: float
    lng: float
    distance_km: float

    @property
    def eta_min(self) -> int:
        return eta_minutes_from_km(self.distance_km)


class RiderLocationStore:
    """Presence + geospatial index for riders. All keys keyed by user id."""

    def __init__(self, redis: Redis, *, presence_ttl_s: int) -> None:
        self._redis = redis
        self._ttl = presence_ttl_s

    async def heartbeat(self, user_id: uuid.UUID, lat: float, lng: float) -> None:
        """Record a rider's position and refresh their presence window."""
        member = str(user_id)
        await self._redis.geoadd(GEO_KEY, [lng, lat, member])
        await self._redis.set(_presence_key(user_id), "1", ex=self._ttl)

    async def go_offline(self, user_id: uuid.UUID) -> None:
        member = str(user_id)
        await self._redis.zrem(GEO_KEY, member)
        await self._redis.delete(_presence_key(user_id))

    async def is_online(self, user_id: uuid.UUID) -> bool:
        return bool(await self._redis.exists(_presence_key(user_id)))

    async def position(self, user_id: uuid.UUID) -> tuple[float, float] | None:
        """One rider's current ``(lat, lng)``, or None if they aren't live.

        Presence-filtered on purpose: a rider who went offline is still in the
        GEO set until the reaper runs, and their last fix only gets staler. A
        caller plotting a "here is your rider" dot must not be handed a position
        from ten minutes ago as though it were current.
        """
        if not await self.is_online(user_id):
            return None
        result = await self._redis.geopos(GEO_KEY, str(user_id))
        if not result or result[0] is None:
            return None
        lng, lat = result[0]
        return float(lat), float(lng)

    async def nearby(
        self,
        lat: float,
        lng: float,
        *,
        radius_km: float,
        limit: int,
        exclude: set[uuid.UUID] | None = None,
    ) -> list[NearbyRider]:
        """Online riders within ``radius_km``, nearest first, presence-filtered."""
        exclude = exclude or set()
        raw = await self._redis.geosearch(
            GEO_KEY,
            longitude=lng,
            latitude=lat,
            radius=radius_km,
            unit="km",
            sort="ASC",
            count=limit + len(exclude) + 8,  # headroom for filtered-out members
            withcoord=True,
            withdist=True,
        )
        results: list[NearbyRider] = []
        for member, dist, (rlng, rlat) in raw:
            try:
                user_id = uuid.UUID(member)
            except ValueError:
                continue
            if user_id in exclude:
                continue
            if not await self.is_online(user_id):
                await self._redis.zrem(GEO_KEY, member)  # opportunistic cleanup
                continue
            results.append(NearbyRider(user_id, float(rlat), float(rlng), float(dist)))
            if len(results) >= limit:
                break
        return results

    async def reap_stale(self) -> int:
        """Drop GEO members whose presence key has expired. Returns count removed."""
        members = await self._redis.zrange(GEO_KEY, 0, -1)
        removed = 0
        for member in members:
            try:
                user_id = uuid.UUID(member)
            except ValueError:
                continue
            if not await self.is_online(user_id):
                await self._redis.zrem(GEO_KEY, member)
                removed += 1
        return removed
