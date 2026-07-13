"""Shared agent lifecycle: OTP login and identity.

There is no registration endpoint. The first successful OTP verify for a phone
auto-creates the user as a ``sender`` (app/modules/users/service.py). Phones are
derived from the agent index so reruns reuse the same users rather than filling
the database with strangers.
"""
from __future__ import annotations

import asyncio
import logging

from simulator.api import ApiClient, ApiError
from simulator.config import OTP_CODE, Config

log = logging.getLogger("sim.agent")


class Agent:
    role = "sender"

    def __init__(self, index: int, phone: str, api: ApiClient, cfg: Config) -> None:
        self.index = index
        self.phone = phone
        self.api = api
        self.cfg = cfg
        self.user_id: str = ""
        self.token: str = ""

    @property
    def name(self) -> str:
        return f"{self.role}-{self.index}"

    async def login(self) -> None:
        await self.api.post("/auth/otp/request", json={"phone": self.phone})
        body = await self.api.post(
            "/auth/otp/verify", json={"phone": self.phone, "code": OTP_CODE}
        )
        self.token = body["access_token"]
        self.api.token = self.token
        # The user id doubles as the Redis GEO member and the rider WS channel key.
        self.user_id = body["user"]["id"]
        await self._await_account_visible()
        log.info("%s logged in as %s (%s)", self.name, self.user_id[:8], self.phone)

    async def _await_account_visible(self, attempts: int = 5) -> None:
        """Block until the freshly-created account is readable.

        ``otp/verify`` can return a token a moment before the new user row is
        visible to the next request (observed once against a cold API). Confirm
        it here so a later 404 unambiguously means a real bug, not a startup race.
        """
        for attempt in range(attempts):
            try:
                await self.api.get("/users/me")
                return
            except ApiError as exc:
                if exc.status != 404 or attempt == attempts - 1:
                    raise
                delay = 0.2 * 2**attempt
                log.warning(
                    "%s: account %s not visible yet, retrying in %.1fs",
                    self.name, self.user_id[:8], delay,
                )
                await asyncio.sleep(delay)

    async def sleep_until(self, stop: asyncio.Event, seconds: float) -> bool:
        """Sleep, waking early if ``stop`` is set. Returns True if we should stop."""
        try:
            await asyncio.wait_for(stop.wait(), timeout=seconds)
        except asyncio.TimeoutError:
            return False
        return True
