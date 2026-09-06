"""Live rider positions and presence, backed by Redis GEO.

Driver location is high-write and ephemeral, so it lives in Redis rather than
Postgres (no PostGIS). Two structures per rider (keyed by the rider's *user id*,
which is also the delivery's ``rider_id`` and the WS channel key):

* a single GEO set ``riders:geo`` (a sorted set) holding everyone's coordinates;
* two presence keys, both refreshed on every heartbeat:
  * ``rider:{user_id}:online`` — a short TTL marking that the rider is heartbeating
    *right now*. Only the live tracking dot reads it, so a sender is never shown a
    stale fix as though it were current.
  * ``rider:{user_id}:available`` — a longer TTL marking that the rider heartbeated
    *recently enough* to still be offered work. Dispatch eligibility reads this, so a
    rider who backgrounds the app (and whose heartbeat therefore stops) keeps
    receiving offers for a grace window instead of dropping offline within seconds.

A rider whose app dies simply ages out of both. Stale members linger in the GEO set
until the reaper (or the next filtered query) drops them.
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import TYPE_CHECKING

from app.core.tenancy import tenant_key

if TYPE_CHECKING:
    from redis.asyncio import Redis

_AVG_SPEED_KMH = 25.0  # rough okada speed for ETA estimates


# One GEO index per fleet, not one shared one. A single ``riders:geo`` would
# mean a GEOSEARCH for a job in one fleet returning another fleet's riders —
# the most direct cross-tenant leak in the system, and one Postgres policies
# cannot see (risk D1). It is a function rather than a constant for that reason.
def geo_key() -> str:
    return tenant_key("riders:geo")


def _presence_key(user_id: uuid.UUID) -> str:
    return tenant_key("rider", user_id, "online")


def _available_key(user_id: uuid.UUID) -> str:
    return tenant_key("rider", user_id, "available")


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


@dataclass(slots=True)
class LivePosition:
    """Where one rider is, right now, for a board that draws all of them."""

    user_id: uuid.UUID
    lat: float
    lng: float


class RiderLocationStore:
    """Presence + geospatial index for riders. All keys keyed by user id."""

    def __init__(
        self,
        redis: Redis,
        *,
        presence_ttl_s: int,
        available_ttl_s: int | None = None,
    ) -> None:
        self._redis = redis
        self._ttl = presence_ttl_s
        # Falls back to the live TTL when unset, so a caller that doesn't opt into
        # the grace window behaves exactly as it did before it existed.
        self._available_ttl = available_ttl_s or presence_ttl_s

    async def heartbeat(self, user_id: uuid.UUID, lat: float, lng: float) -> None:
        """Record a rider's position and refresh both presence windows."""
        member = str(user_id)
        await self._redis.geoadd(geo_key(), [lng, lat, member])
        await self._redis.set(_presence_key(user_id), "1", ex=self._ttl)
        await self._redis.set(_available_key(user_id), "1", ex=self._available_ttl)

    async def go_offline(self, user_id: uuid.UUID) -> None:
        member = str(user_id)
        await self._redis.zrem(geo_key(), member)
        await self._redis.delete(_presence_key(user_id), _available_key(user_id))

    async def is_online(self, user_id: uuid.UUID) -> bool:
        return bool(await self._redis.exists(_presence_key(user_id)))

    async def is_available(self, user_id: uuid.UUID) -> bool:
        """Whether the rider heartbeated recently enough to still be offered work.

        Outlives :meth:`is_online` by the grace window, so a rider who backgrounds
        the app stays offer-eligible (and reachable by push) instead of vanishing
        the moment their heartbeat stops.
        """
        return bool(await self._redis.exists(_available_key(user_id)))

    async def position(self, user_id: uuid.UUID) -> tuple[float, float] | None:
        """One rider's current ``(lat, lng)``, or None if they aren't live.

        Presence-filtered on purpose: a rider who went offline is still in the
        GEO set until the reaper runs, and their last fix only gets staler. A
        caller plotting a "here is your rider" dot must not be handed a position
        from ten minutes ago as though it were current.
        """
        if not await self.is_online(user_id):
            return None
        result = await self._redis.geopos(geo_key(), str(user_id))
        if not result or result[0] is None:
            return None
        lng, lat = result[0]
        return float(lat), float(lng)

    async def all_positions(self) -> list[LivePosition]:
        """Every rider in this fleet who is heartbeating now, with their fix.

        The board's question, which is not the dispatch question :meth:`nearby`
        answers. ``nearby`` is point-based — "who is close to this pickup" — and
        the board has no point: it wants the idle riders most of all, because
        those are the ones a dispatcher can actually give work to.

        Filtered on live presence like :meth:`position`, not on availability
        like :meth:`nearby`. A dot on a map is read as "my rider is there now",
        and a ten-minute-old fix drawn as current is a worse answer than no dot.
        """
        members = await self._redis.zrange(geo_key(), 0, -1)
        if not members:
            return []
        coords = await self._redis.geopos(geo_key(), *members)
        out: list[LivePosition] = []
        for member, point in zip(members, coords, strict=False):
            if point is None:
                continue
            try:
                user_id = uuid.UUID(member)
            except ValueError:
                continue
            if not await self.is_online(user_id):
                continue
            lng, lat = point
            out.append(LivePosition(user_id, float(lat), float(lng)))
        return out

    async def nearby(
        self,
        lat: float,
        lng: float,
        *,
        radius_km: float,
        limit: int,
        exclude: set[uuid.UUID] | None = None,
    ) -> list[NearbyRider]:
        """Available riders within ``radius_km``, nearest first, presence-filtered.

        Filtered on availability, not live presence, so a rider who backgrounded the
        app is still offered nearby work throughout the grace window.
        """
        exclude = exclude or set()
        raw = await self._redis.geosearch(
            geo_key(),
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
            if not await self.is_available(user_id):
                await self._redis.zrem(geo_key(), member)  # opportunistic cleanup
                continue
            results.append(NearbyRider(user_id, float(rlat), float(rlng), float(dist)))
            if len(results) >= limit:
                break
        return results

    async def reap_stale(self) -> int:
        """Drop GEO members whose availability window has lapsed. Returns count removed.

        Keyed on availability, not live presence, so a backgrounded rider stays in the
        index (and dispatchable) until their grace window ends.
        """
        members = await self._redis.zrange(geo_key(), 0, -1)
        removed = 0
        for member in members:
            try:
                user_id = uuid.UUID(member)
            except ValueError:
                continue
            if not await self.is_available(user_id):
                await self._redis.zrem(geo_key(), member)
                removed += 1
        return removed
