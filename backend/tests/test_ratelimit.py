"""Tests for per-client rate limiting on the OTP endpoints.

The limiter is fail-open and only active with a Redis backend, so these tests
inject the fake Redis via the ``get_rate_limit_redis`` override.
"""
from __future__ import annotations

import pytest_asyncio
from httpx import AsyncClient

from app.core.ratelimit import get_rate_limit_redis
from app.main import app

TEST_PHONE = "+233241234567"
DEV_CODE = "000000"


@pytest_asyncio.fixture
def limiter_on(fake_redis):
    """Activate rate limiting by pointing the limiter at the fake Redis."""
    app.dependency_overrides[get_rate_limit_redis] = lambda: fake_redis
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_rate_limit_redis, None)


async def test_otp_request_rate_limited(
    client: AsyncClient, limiter_on
) -> None:
    # Default limit is 5 per window; the 6th request in the window is blocked.
    for _ in range(5):
        ok = await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
        assert ok.status_code == 202, ok.text

    blocked = await client.post("/api/v1/auth/otp/request", json={"phone": TEST_PHONE})
    assert blocked.status_code == 429
    # A 429 carries the semantic `rate_limited` code and a Retry-After header,
    # so a client can tell it apart from any other error and knows how long to
    # back off.
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert int(blocked.headers["Retry-After"]) > 0


async def test_otp_verify_rate_limited(client: AsyncClient, limiter_on) -> None:
    # Default verify limit is 10; the 11th attempt is blocked (wrong codes 401).
    for _ in range(10):
        await client.post(
            "/api/v1/auth/otp/verify",
            json={"phone": TEST_PHONE, "code": "999999"},
        )
    blocked = await client.post(
        "/api/v1/auth/otp/verify",
        json={"phone": TEST_PHONE, "code": DEV_CODE},
    )
    assert blocked.status_code == 429


async def test_no_limit_without_redis_backend(client: AsyncClient) -> None:
    # No backend → limiter fails open → repeated requests all succeed.
    app.dependency_overrides[get_rate_limit_redis] = lambda: None
    try:
        for _ in range(8):
            res = await client.post(
                "/api/v1/auth/otp/request", json={"phone": TEST_PHONE}
            )
            assert res.status_code == 202
    finally:
        app.dependency_overrides.pop(get_rate_limit_redis, None)
