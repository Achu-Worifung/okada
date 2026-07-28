"""A thin aiohttp wrapper that speaks the backend's error envelope.

Every failure the API returns looks like
``{"error": {"code": ..., "message": ..., "details": ...}}`` (app/core/exceptions.py),
so decode it once here and raise something readable. Callers care about
``ApiError.status`` — notably 409 on a lost offer race, which is an expected
outcome under contention rather than a bug.
"""
from __future__ import annotations

import logging
from typing import Any

import aiohttp

log = logging.getLogger("sim.api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict[str, Any]) -> None:
        self.status = status
        self.code = code
        self.message = message
        self.details = details
        super().__init__(f"HTTP {status} {code}: {message}")


class ApiClient:
    """One per simulated user — holds that user's token; the session is shared."""

    def __init__(self, session: aiohttp.ClientSession, api_base: str) -> None:
        self._session = session
        self._base = api_base.rstrip("/")
        self.token: str | None = None

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"} if self.token else {}

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base}{path}"
        async with self._session.request(
            method, url, json=json, params=params, headers=self._headers()
        ) as resp:
            if resp.status == 204:
                return None
            body = await self._body(resp)
            if resp.status >= 400:
                raise self._to_error(resp.status, body)
            return body

    @staticmethod
    async def _body(resp: aiohttp.ClientResponse) -> Any:
        try:
            return await resp.json(content_type=None)
        except Exception:  # noqa: BLE001 - non-JSON error pages exist
            return {"raw": await resp.text()}

    @staticmethod
    def _to_error(status: int, body: Any) -> ApiError:
        envelope = body.get("error") if isinstance(body, dict) else None
        if isinstance(envelope, dict):
            return ApiError(
                status,
                envelope.get("code", "unknown"),
                envelope.get("message", ""),
                envelope.get("details", {}),
            )
        return ApiError(status, "unknown", str(body), {})

    async def request_file(
        self,
        method: str,
        path: str,
        *,
        field: str,
        filename: str,
        data: bytes,
        content_type: str,
    ) -> Any:
        """Send a single-file multipart request (rider verification uploads)."""
        url = f"{self._base}{path}"
        form = aiohttp.FormData()
        form.add_field(field, data, filename=filename, content_type=content_type)
        async with self._session.request(
            method, url, data=form, headers=self._headers()
        ) as resp:
            if resp.status == 204:
                return None
            body = await self._body(resp)
            if resp.status >= 400:
                raise self._to_error(resp.status, body)
            return body

    async def get(self, path: str, **kw: Any) -> Any:
        return await self.request("GET", path, **kw)

    async def post(self, path: str, **kw: Any) -> Any:
        return await self.request("POST", path, **kw)

    async def patch(self, path: str, **kw: Any) -> Any:
        return await self.request("PATCH", path, **kw)

    async def put_file(self, path: str, **kw: Any) -> Any:
        return await self.request_file("PUT", path, **kw)
