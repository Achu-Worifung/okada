"""Lightweight per-client rate limiting.

A fixed-window counter in Redis (``INCR`` + first-hit ``EXPIRE``) keyed by client
identity and a named scope. Attached to abuse-prone endpoints (OTP request/verify)
as a route dependency.

**Fail-open by design.** If Redis isn't configured or a backend call errors, the
limiter allows the request rather than locking users out — rate limiting is a
protective layer, never a hard gate on availability. It therefore only actually
limits in deployments where Redis is present (the same ones running dispatch).
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitedError
from app.core.logging import get_logger
from app.core.tenancy import active_tenant_id

logger = get_logger(__name__)


def get_rate_limit_redis():
    """The Redis client used for rate limiting, or ``None`` when unavailable.

    Overridden in tests to inject a fake Redis; returns ``None`` (→ fail-open)
    whenever Redis isn't configured, so auth still works in bare dev.
    """
    from app.core.redis import get_redis, redis_enabled

    if not redis_enabled():
        return None
    try:
        return get_redis()
    except Exception:  # noqa: BLE001 - never let limiter wiring break a request
        return None


RateLimitRedisDep = Annotated[object, Depends(get_rate_limit_redis)]


class RateLimiter:
    def __init__(self, redis) -> None:
        self._redis = redis

    async def allow(self, key: str, *, limit: int, window_s: int) -> bool:
        """Register a hit; True if still within ``limit`` for the current window."""
        try:
            count = await self._redis.incr(key)
            if count == 1:
                await self._redis.expire(key, window_s)
            return count <= limit
        except Exception:  # noqa: BLE001 - a limiter outage must not 500 the caller
            logger.warning("ratelimit_backend_error", key=key)
            return True


def _client_identity(request: Request) -> str:
    """Best-effort caller identity for limiting: first X-Forwarded-For hop (behind
    a proxy) or the peer address."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "anon"


def rate_limit(scope: str, limit_attr: str, window_attr: str):
    """Build a route dependency limiting ``scope`` per client, reading the numeric
    limit/window from settings (so they're configurable, not baked in)."""

    async def dependency(
        request: Request,
        redis: RateLimitRedisDep,
        settings: Annotated[Settings, Depends(get_settings)],
    ) -> None:
        limit = getattr(settings, limit_attr)
        window_s = getattr(settings, window_attr)
        if redis is None or limit <= 0:
            return  # fail-open / disabled
        # Per tenant as well as per client: a global bucket means one busy
        # fleet's traffic throttles another's, and a shared NAT in Accra is one
        # client identity for a whole office (risk D9).
        key = f"rl:t:{active_tenant_id()}:{scope}:{_client_identity(request)}"
        if not await RateLimiter(redis).allow(key, limit=limit, window_s=window_s):
            raise RateLimitedError(
                "Too many requests. Please slow down and try again shortly.",
                retry_after=window_s,
            )

    return dependency


# Named limiters for the OTP endpoints (SMS-cost abuse + brute force).
otp_request_rate_limit = rate_limit(
    "otp_request", "otp_request_limit", "otp_request_window_s"
)
otp_verify_rate_limit = rate_limit(
    "otp_verify", "otp_verify_limit", "otp_verify_window_s"
)
