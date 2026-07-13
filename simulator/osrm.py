"""OSRM routing client — the only module that knows OSRM speaks ``(lng, lat)``.

``router.project-osrm.org`` is a fair-use demo server, so requests are serialised
behind a semaphore, spaced apart, and cached on disk. Any failure degrades to a
straight line rather than killing the run: a simulation should not depend on a
third party being up.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from pathlib import Path

import aiohttp

from simulator.geo import LatLng, Route, straight_line

log = logging.getLogger("sim.osrm")

OSRM_URL = "https://router.project-osrm.org/route/v1/driving"


class OsrmClient:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        *,
        cache_dir: Path,
        offline: bool = False,
        min_interval_s: float = 1.1,
        timeout_s: float = 15.0,
    ) -> None:
        self._session = session
        self._cache_dir = cache_dir
        self._offline = offline
        self._min_interval = min_interval_s
        self._timeout = timeout_s
        self._gate = asyncio.Semaphore(1)
        self._last_call = 0.0
        self.calls = 0
        self.cache_hits = 0
        self.fallbacks = 0
        if not offline:
            cache_dir.mkdir(parents=True, exist_ok=True)

    async def route(self, origin: LatLng, dest: LatLng) -> Route:
        if self._offline:
            return straight_line(origin, dest)

        cached = self._read_cache(origin, dest)
        if cached is not None:
            self.cache_hits += 1
            return Route(cached)

        try:
            points = await self._fetch(origin, dest)
        except Exception as exc:  # noqa: BLE001 - any OSRM failure degrades, never aborts
            self.fallbacks += 1
            log.warning("osrm failed (%s: %s) — falling back to a straight line", type(exc).__name__, exc)
            return straight_line(origin, dest)

        self._write_cache(origin, dest, points)
        return Route(points)

    async def _fetch(self, origin: LatLng, dest: LatLng) -> list[LatLng]:
        # OSRM wants lng,lat — the one place in the simulator where that is true.
        coords = f"{origin.lng},{origin.lat};{dest.lng},{dest.lat}"
        url = f"{OSRM_URL}/{coords}"
        params = {"overview": "full", "geometries": "geojson"}

        async with self._gate:
            wait = self._min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                await asyncio.sleep(wait)
            self.calls += 1
            timeout = aiohttp.ClientTimeout(total=self._timeout)
            async with self._session.get(url, params=params, timeout=timeout) as resp:
                resp.raise_for_status()
                body = await resp.json()
            self._last_call = time.monotonic()

        if body.get("code") != "Ok" or not body.get("routes"):
            raise RuntimeError(f"OSRM returned code={body.get('code')!r}")

        coordinates = body["routes"][0]["geometry"]["coordinates"]
        if len(coordinates) < 2:
            raise RuntimeError("OSRM returned a degenerate geometry")
        return [LatLng(lat, lng) for lng, lat in coordinates]

    # ----- disk cache --------------------------------------------------------

    def _cache_path(self, origin: LatLng, dest: LatLng) -> Path:
        key = f"{origin.lat:.5f},{origin.lng:.5f};{dest.lat:.5f},{dest.lng:.5f}"
        return self._cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()[:24]}.json"

    def _read_cache(self, origin: LatLng, dest: LatLng) -> list[LatLng] | None:
        path = self._cache_path(origin, dest)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            return None
        return [LatLng(lat, lng) for lat, lng in raw]

    def _write_cache(self, origin: LatLng, dest: LatLng, points: list[LatLng]) -> None:
        try:
            self._cache_path(origin, dest).write_text(
                json.dumps([[p.lat, p.lng] for p in points])
            )
        except OSError as exc:  # pragma: no cover - cache is an optimisation
            log.debug("could not write route cache: %s", exc)
