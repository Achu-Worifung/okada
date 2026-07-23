"""A simulated okada rider: goes online, listens for offers, drives real routes.

Three things run concurrently for a rider's whole life:

* a **heartbeat** posting ``self.position`` to ``POST /riders/location`` every few
  seconds — this is what keeps them in the Redis GEO index (presence TTL is 15s)
  and, once they are on a job, what feeds the sender's live map;
* an **offer listener** on ``WS /ws/rider`` — the WebSocket is receive-only, so
  offers arrive here but nothing is ever sent back over it;
* a **job** task, spawned on accept, that walks the OSRM polyline.

Movement and heartbeat are deliberately on separate clocks. The tick rate is a
free parameter; the presence TTL is not.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random

from simulator.agents.base import Agent
from simulator.api import ApiClient, ApiError
from simulator.config import BBox, Config
from simulator.geo import LatLng, random_point_in_bbox
from simulator.metrics import Metrics
from simulator.osrm import OsrmClient

try:  # websockets >= 14
    from websockets.asyncio.client import connect
except ImportError:  # pragma: no cover - older websockets
    from websockets.client import connect  # type: ignore[no-redef]

log = logging.getLogger("sim.rider")

# The documents a rider must submit to get verified (backend DocumentType). In
# dev mode (PROVIDERS_LIVE=false) uploads auto-approve, so submitting these is
# all a simulated rider needs before it may go online.
_REQUIRED_DOCS = ("ghana_card", "license", "insurance", "selfie")

# Smallest valid 1x1 PNG — enough to satisfy the upload's content-type check.
_TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4"
    "890000000a49444154789c6360000002000154a24f200000000049454e44ae426082"
)


class RiderAgent(Agent):
    role = "rider"

    def __init__(
        self,
        index: int,
        api: ApiClient,
        cfg: Config,
        osrm: OsrmClient,
        metrics: Metrics,
        rng: random.Random,
        spawn: LatLng,
    ) -> None:
        super().__init__(index, f"{cfg.rider_phone_prefix}{index:02d}", api, cfg)
        self.osrm = osrm
        self.metrics = metrics
        self.rng = rng
        self.position = spawn
        self.jobs_completed = 0
        self._busy = False
        self._stop = asyncio.Event()
        self._tasks: set[asyncio.Task[None]] = set()
        self._tg: asyncio.TaskGroup | None = None

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        await self.login()
        await self.api.patch("/users/me", json={"role": "rider"})
        await self._get_verified()
        await self.api.post(
            "/riders/online",
            json={
                "is_online": True,
                "current_lat": self.position.lat,
                "current_lng": self.position.lng,
            },
        )
        log.info("%s online at %s", self.name, self.position)

        try:
            async with asyncio.TaskGroup() as tg:
                self._tg = tg
                tg.create_task(self._heartbeat_loop())
                tg.create_task(self._offer_loop())
        finally:
            await self._go_offline()

    async def _get_verified(self) -> None:
        """Submit the required documents so the rider clears the online gate.

        Idempotent across reruns (uploads replace by type). Relies on dev-mode
        auto-approval; against a live backend these would stay pending and the
        rider could not go online — but the simulator is a dev-only tool.
        """
        for doc in _REQUIRED_DOCS:
            await self.api.put_file(
                f"/riders/verification/documents/{doc}",
                field="file",
                filename=f"{doc}.png",
                data=_TINY_PNG,
                content_type="image/png",
            )
        log.info("%s verified (%d docs)", self.name, len(_REQUIRED_DOCS))

    async def _go_offline(self) -> None:
        # Leave the GEO index clean, or the next run inherits phantom riders that
        # never heartbeat and quietly absorb offers until their TTL lapses.
        with contextlib.suppress(Exception):
            await self.api.post("/riders/online", json={"is_online": False})
        log.info("%s offline after %d job(s)", self.name, self.jobs_completed)

    # ----- heartbeat ---------------------------------------------------------

    async def _heartbeat_loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self.api.post(
                    "/riders/location",
                    json={"lat": self.position.lat, "lng": self.position.lng},
                )
            except ApiError as exc:
                log.warning("%s heartbeat failed: %s", self.name, exc)
            if await self.sleep_until(self._stop, self.cfg.heartbeat_s):
                return

    # ----- offers ------------------------------------------------------------

    async def _offer_loop(self) -> None:
        uri = f"{self.cfg.ws_base}/ws/rider?token={self.token}"
        async for ws in connect(uri):
            closer = asyncio.create_task(self._close_when_stopped(ws))
            try:
                async for raw in ws:
                    await self._on_offer(json.loads(raw))
            except Exception as exc:  # noqa: BLE001 - reconnect on any socket fault
                if not self._stop.is_set():
                    log.warning("%s offer socket dropped (%s); reconnecting", self.name, exc)
            finally:
                closer.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await closer
            if self._stop.is_set():
                return

    async def _close_when_stopped(self, ws: object) -> None:
        await self._stop.wait()
        with contextlib.suppress(Exception):
            await ws.close()  # type: ignore[attr-defined]

    async def _on_offer(self, msg: dict) -> None:
        if msg.get("type") != "offer":
            return
        did = msg["delivery_id"]
        self.metrics.record_offer(did, self.user_id)

        # Already carrying a package, or rolling the dice against us: decline so
        # dispatch immediately walks on to the next candidate.
        if self._busy or self.rng.random() < self.cfg.decline_prob:
            reason = "busy" if self._busy else "chose to"
            log.info("%s declines %s (%s)", self.name, did[:8], reason)
            with contextlib.suppress(ApiError):
                await self.api.post(f"/riders/offers/{did}/decline")
            self.metrics.record_decline(did)
            return

        assert self._tg is not None  # set before the offer loop starts
        self._busy = True
        task = self._tg.create_task(self._run_job(msg))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    # ----- the job -----------------------------------------------------------

    async def _run_job(self, offer: dict) -> None:
        did = offer["delivery_id"]
        if self.cfg.accept_delay_s:
            await asyncio.sleep(self.cfg.accept_delay_s)
        try:
            await self.api.post(f"/riders/offers/{did}/accept")
        except ApiError as exc:
            if exc.status == 409:
                # Another rider won the WATCH/MULTI race, or the offer lapsed.
                # Expected under contention — count it, stay available.
                self.metrics.record_conflict(did)
                log.info("%s lost the race for %s", self.name, did[:8])
                self._busy = False
                return
            self._busy = False
            raise

        self.metrics.record_accept(did, self.user_id)
        pickup = LatLng(offer["pickup"]["lat"], offer["pickup"]["lng"])
        dropoff = LatLng(offer["dropoff"]["lat"], offer["dropoff"]["lng"])
        log.info(
            "%s accepted %s - %.1fkm job, GHS %.2f",
            self.name, did[:8], offer["distance_km"], offer["total_fare"],
        )

        try:
            await self._drive_to(pickup)
            await self._advance(did, "picked_up")
            # picked_up -> in_transit -> delivered; there is no direct edge to
            # delivered (DELIVERY_TRANSITIONS in app/modules/enums.py).
            await self._advance(did, "in_transit")

            await self._drive_to(dropoff, origin=pickup)
            await self._advance(did, "delivered")
            self.jobs_completed += 1
            log.info("%s delivered %s", self.name, did[:8])
        finally:
            self._busy = False

    async def _drive_to(self, dest: LatLng, origin: LatLng | None = None) -> None:
        route = await self.osrm.route(origin or self.position, dest)
        per_tick_km = self.cfg.effective_kmh * self.cfg.tick_s / 3600.0
        travelled = 0.0

        while travelled < route.length_km and not self._stop.is_set():
            travelled += per_tick_km
            self.position = route.point_at(travelled)
            await asyncio.sleep(self.cfg.tick_s)

        self.position = dest

    async def _advance(self, delivery_id: str, status: str) -> None:
        await self.api.post(
            f"/riders/deliveries/{delivery_id}/status",
            json={"status": status, "lat": self.position.lat, "lng": self.position.lng},
        )


def spawn_points(
    rng: random.Random, count: int, bbox: BBox, *, clustered: bool = False
) -> list[LatLng]:
    """Where riders start.

    Spread across the sampling box, so every rider is inside the backend's
    ``DISPATCH_RADIUS_MAX_KM`` of any pickup drawn from the same box. Clustered
    mode stacks them all on the box centre, making them equidistant from every
    pickup — the fastest way to force several riders to race for one offer.
    """
    if clustered:
        centre = LatLng((bbox.min_lat + bbox.max_lat) / 2, (bbox.min_lng + bbox.max_lng) / 2)
        return [centre] * count
    return [random_point_in_bbox(rng, bbox) for _ in range(count)]
