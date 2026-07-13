"""A simulated customer: books packages and watches them move.

The tracking WebSocket replays the delivery's whole event history on connect
(app/modules/tracking/router.py), so opening it after ``POST /deliveries`` still
sees the ``pending`` event — there is no race to lose.

Two frame types arrive on that socket: ``event`` (status transitions) and
``location`` (the rider's live GPS, republished by their heartbeat). A delivered
job with zero location frames means the heartbeat→broadcast path is broken, which
is why they are counted.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import random

from simulator.agents.base import Agent
from simulator.api import ApiClient
from simulator.config import (
    DISPATCH_RADIUS_MAX_KM,
    LANDMARKS,
    PACKAGE_NOTES,
    PACKAGE_SIZES,
    RECIPIENTS,
    Config,
)
from simulator.geo import LatLng, haversine_km, nearest_landmark, random_point_in_bbox
from simulator.metrics import TERMINAL, Metrics

try:  # websockets >= 14
    from websockets.asyncio.client import connect
except ImportError:  # pragma: no cover - older websockets
    from websockets.client import connect  # type: ignore[no-redef]

log = logging.getLogger("sim.sender")


class SenderAgent(Agent):
    role = "sender"

    def __init__(
        self,
        index: int,
        api: ApiClient,
        cfg: Config,
        metrics: Metrics,
        rng: random.Random,
    ) -> None:
        super().__init__(index, f"{cfg.sender_phone_prefix}{index:02d}", api, cfg)
        self.metrics = metrics
        self.rng = rng

    async def run(self) -> None:
        await self.login()
        for i in range(self.cfg.deliveries_per_customer):
            await self._one_delivery()
            if i + 1 < self.cfg.deliveries_per_customer:
                await asyncio.sleep(self.rng.uniform(0, self.cfg.inter_arrival_s))

    # ----- booking -----------------------------------------------------------

    def _sample_trip(self) -> tuple[LatLng, LatLng]:
        """Reject-sample a pickup/dropoff pair of a sensible length."""
        for _ in range(200):
            pickup = random_point_in_bbox(self.rng, self.cfg.bbox)
            dropoff = random_point_in_bbox(self.rng, self.cfg.bbox)
            if self.cfg.min_trip_km <= haversine_km(pickup, dropoff) <= self.cfg.max_trip_km:
                return pickup, dropoff
        raise RuntimeError(
            "could not sample a trip within "
            f"[{self.cfg.min_trip_km}, {self.cfg.max_trip_km}] km — is the bbox too small?"
        )

    def _booking(self) -> dict:
        pickup, dropoff = self._sample_trip()
        recipient_name, recipient_phone = self.rng.choice(RECIPIENTS)
        return {
            "pickup_address": nearest_landmark(pickup, LANDMARKS),
            "pickup_lat": round(pickup.lat, 6),
            "pickup_lng": round(pickup.lng, 6),
            "dropoff_address": nearest_landmark(dropoff, LANDMARKS),
            "dropoff_lat": round(dropoff.lat, 6),
            "dropoff_lng": round(dropoff.lng, 6),
            "package_size": self.rng.choice(PACKAGE_SIZES),
            "package_description": self.rng.choice(PACKAGE_NOTES),
            "recipient_name": recipient_name,
            "recipient_phone": recipient_phone,
            # Cash keeps payment PENDING and avoids the Paystack provider entirely.
            "payment_method": "cash",
        }

    async def _one_delivery(self) -> None:
        delivery = await self.api.post("/deliveries", json=self._booking())
        did = delivery["id"]
        self.metrics.record_created(did)
        log.info(
            "%s booked %s - %.1fkm, GHS %.2f, %s -> %s",
            self.name, did[:8], delivery["distance_km"], delivery["total_fare"],
            delivery["pickup_address"].split(" — ")[0],
            delivery["dropoff_address"].split(" — ")[0],
        )

        # Dispatch can only see riders inside DISPATCH_RADIUS_MAX_KM of the pickup.
        # Log the available supply so an unmatched delivery is immediately legible
        # as "nobody was in range" rather than "the pipeline is broken".
        await self._log_supply(delivery["pickup_lat"], delivery["pickup_lng"])

        try:
            async with asyncio.timeout(self.cfg.delivery_timeout_s):
                await self._track(did)
        except TimeoutError:
            self.metrics.record_sender_timeout(did)
            log.error(
                "%s gave up on %s after %.0fs with no terminal status",
                self.name, did[:8], self.cfg.delivery_timeout_s,
            )

    async def _log_supply(self, lat: float, lng: float) -> None:
        nearby = await self.api.get(
            "/riders/nearby",
            params={"lat": str(lat), "lng": str(lng), "radius_km": str(DISPATCH_RADIUS_MAX_KM)},
        )
        if not nearby:
            log.warning(
                "%s: NO riders within %.0fkm of pickup — this delivery will expire",
                self.name, DISPATCH_RADIUS_MAX_KM,
            )
            return
        log.info(
            "%s: %d rider(s) within %.0fkm, nearest %.2fkm",
            self.name, len(nearby), DISPATCH_RADIUS_MAX_KM, nearby[0]["distance_km"],
        )

    # ----- tracking ----------------------------------------------------------

    async def _track(self, delivery_id: str) -> None:
        uri = f"{self.cfg.ws_base}/track/{delivery_id}?token={self.token}"
        async with connect(uri) as ws:
            async for raw in ws:
                msg = json.loads(raw)
                kind = msg.get("type")

                if kind == "location":
                    self.metrics.record_location_frame(delivery_id)
                    continue

                if kind != "event":
                    continue

                status = msg["status"]
                self.metrics.record_event(delivery_id, status)
                log.info("%s sees %s -> %s", self.name, delivery_id[:8], status)
                if status in TERMINAL:
                    with contextlib.suppress(Exception):
                        await ws.close()
                    return
