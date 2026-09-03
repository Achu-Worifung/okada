"""FastAPI dependencies for the rider side (Redis-backed stores).

Isolated here so the request handlers and the tests share one wiring point:
tests override :func:`get_redis_client` with a fake Redis and everything else
(location store, offer store) is built on top of it.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Annotated

from fastapi import Depends

from app.core.redis import redis_enabled
from app.core.security import DbSession
from app.modules.deliveries.factory import build_delivery_service
from app.modules.deliveries.service import DeliveryService
from app.modules.dispatch.dispatcher import CeleryDispatcher, NullDispatcher
from app.modules.dispatch.factory import build_dispatch_service
from app.modules.dispatch.offer_store import OfferStore
from app.modules.dispatch.service import DispatchService
from app.modules.riders.location_store import RiderLocationStore
from app.modules.tenant_settings.runtime import RuntimeSettingsDep

if TYPE_CHECKING:
    from redis.asyncio import Redis


def get_redis_client() -> Redis:
    """Return the shared async Redis client (overridden in tests)."""
    from app.core.redis import get_redis

    return get_redis()


RedisDep = Annotated["Redis", Depends(get_redis_client)]


def get_rider_location_store(
    redis: RedisDep,
    settings: RuntimeSettingsDep,
) -> RiderLocationStore:
    return RiderLocationStore(
        redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )


RiderLocationStoreDep = Annotated[RiderLocationStore, Depends(get_rider_location_store)]


def get_optional_rider_location_store(
    settings: RuntimeSettingsDep,
) -> RiderLocationStore | None:
    """The location store, or None on a deployment running without Redis.

    For routes that *read* live positions as an enhancement rather than a
    requirement — public tracking plots the rider's dot when it can, and is a
    perfectly good page when it can't. The client is resolved here instead of
    through :data:`RedisDep` because that dependency raises when no Redis is
    configured, and a dependency that raises would turn a missing nicety into
    a 500 before the handler ever runs.
    """
    try:
        redis = get_redis_client()
    except RuntimeError:
        return None
    return RiderLocationStore(
        redis,
        presence_ttl_s=settings.rider_presence_ttl_s,
        available_ttl_s=settings.rider_available_ttl_s,
    )


OptionalRiderLocationStoreDep = Annotated[
    RiderLocationStore | None, Depends(get_optional_rider_location_store)
]


def get_offer_store(
    redis: RedisDep,
    settings: RuntimeSettingsDep,
) -> OfferStore:
    # Same TTL slack the dispatch service uses, so both agree on when state expires.
    return OfferStore(redis, state_ttl_s=settings.dispatch_deadline_s + 60)


OfferStoreDep = Annotated[OfferStore, Depends(get_offer_store)]


def get_dispatch_service(
    session: DbSession,
    redis: RedisDep,
    settings: RuntimeSettingsDep,
) -> DispatchService:
    dispatcher = CeleryDispatcher() if redis_enabled() else NullDispatcher()
    return build_dispatch_service(session, redis, settings, dispatcher)


DispatchServiceDep = Annotated[DispatchService, Depends(get_dispatch_service)]


def get_delivery_service(
    session: DbSession,
    settings: RuntimeSettingsDep,
) -> DeliveryService:
    return build_delivery_service(session, settings)


DeliveryServiceDep = Annotated[DeliveryService, Depends(get_delivery_service)]


def get_optional_offer_store(
    settings: RuntimeSettingsDep,
) -> OfferStore | None:
    """The dispatch pipeline's state, or None without Redis.

    For callers that clear offer state as a precaution rather than a
    requirement — the console's assign, which wipes an in-flight offer so the
    dispatch loop cannot land a second acceptance on a job a human just placed.
    With no Redis there is no dispatch loop and so nothing to race.
    """
    try:
        redis = get_redis_client()
    except RuntimeError:
        return None
    return OfferStore(redis, state_ttl_s=settings.dispatch_deadline_s + 60)


OptionalOfferStoreDep = Annotated[OfferStore | None, Depends(get_optional_offer_store)]
