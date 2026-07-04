"""Async Redis client — realtime pub/sub, driver geo-index, presence and offers.

A single lazily-created client is shared per process (one event loop per process,
whether that is uvicorn or a Celery worker). Everything that needs Redis takes the
client via :func:`get_redis`, so tests can override it with an in-memory fake.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from app.core.config import get_settings

if TYPE_CHECKING:
    from redis.asyncio import Redis

_client: Redis | None = None


def redis_enabled() -> bool:
    """True when a Redis URL is configured (i.e. the full pipeline is available)."""
    return get_settings().redis_url is not None


def get_redis() -> Redis:
    """Return the process-wide async Redis client (created on first use).

    Raises if no ``REDIS_URL`` is configured — callers that must degrade
    gracefully should check :func:`redis_enabled` first.
    """
    global _client
    if _client is None:
        from redis.asyncio import Redis  # imported lazily so tests can stub it

        settings = get_settings()
        if settings.redis_url is None:
            raise RuntimeError("REDIS_URL is not configured.")
        _client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


async def close_redis() -> None:
    """Close the shared client (used on application shutdown)."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
