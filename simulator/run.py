"""Entry point: spin up N riders and M senders against a running OkadaDrop backend.

    python -m simulator.run --drivers 5 --customers 2

Run the preflight seriously. Without Redis the backend silently binds
``NullDispatcher`` and *no offer is ever sent* — deliveries are created, the API
returns 201, and nothing else ever happens. That failure is invisible from the
client side, so we detect it up front rather than letting the run hang.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import random
import sys

import aiohttp

from simulator.agents.rider import RiderAgent, spawn_points
from simulator.agents.sender import SenderAgent
from simulator.api import ApiClient, ApiError
from simulator.config import BBOXES, OTP_CODE, Config
from simulator.metrics import Metrics
from simulator.osrm import OsrmClient

log = logging.getLogger("sim")

PROBE_PHONE = "+233249999999"

REDIS_HELP = """
Dispatch is not wired up: the backend is running without Redis.

`redis_enabled()` is false, so the app binds NullDispatcher and every dispatch
is silently dropped. Deliveries would be created and then sit PENDING forever —
no rider would ever be offered a job.

Fix (easiest):
    cd backend && docker compose up

Or by hand:
    1. add  REDIS_URL=redis://localhost:6379/0  to backend/.env
    2. start Redis
    3. celery -A app.core.celery_app worker -l info
    4. celery -A app.core.celery_app beat   -l info
    5. restart the API
"""


class PreflightError(Exception):
    pass


async def preflight(session: aiohttp.ClientSession, cfg: Config) -> None:
    try:
        async with session.get(f"{cfg.base_url}/health") as resp:
            body = await resp.json()
    except aiohttp.ClientError as exc:
        raise PreflightError(
            f"cannot reach the API at {cfg.base_url} ({exc}).\n"
            "Start it with:  cd backend && uvicorn app.main:app --reload"
        ) from exc
    if body != {"status": "ok"}:
        raise PreflightError(f"unexpected /health response: {body!r}")

    # A rider-facing endpoint is the cheapest probe for Redis: get_redis() raises
    # when REDIS_URL is unset, which surfaces as a 500 internal_error.
    probe = ApiClient(session, cfg.api_base)
    await probe.post("/auth/otp/request", json={"phone": PROBE_PHONE})
    verified = await probe.post(
        "/auth/otp/verify", json={"phone": PROBE_PHONE, "code": OTP_CODE}
    )
    probe.token = verified["access_token"]

    try:
        await probe.get("/riders/nearby", params={"lat": "5.60", "lng": "-0.18"})
    except ApiError as exc:
        if exc.status >= 500:
            raise PreflightError(REDIS_HELP) from exc
        raise

    log.info("preflight ok - API up, Redis reachable")


async def simulate(cfg: Config, clustered: bool) -> int:
    metrics = Metrics()
    rng = random.Random(cfg.seed)

    api_session = aiohttp.ClientSession(
        timeout=aiohttp.ClientTimeout(total=20),
        connector=aiohttp.TCPConnector(limit=64),
    )
    osrm_session = aiohttp.ClientSession(headers={"User-Agent": "okada-simulator/0.1"})
    osrm = OsrmClient(osrm_session, cache_dir=cfg.cache_dir, offline=cfg.offline)

    try:
        await preflight(api_session, cfg)

        spawns = spawn_points(rng, cfg.drivers, cfg.bbox, clustered=clustered)
        riders = [
            RiderAgent(
                i, ApiClient(api_session, cfg.api_base), cfg, osrm, metrics,
                random.Random(cfg.seed + 1000 + i), spawns[i],
            )
            for i in range(cfg.drivers)
        ]
        senders = [
            SenderAgent(
                i, ApiClient(api_session, cfg.api_base), cfg, metrics,
                random.Random(cfg.seed + 2000 + i),
            )
            for i in range(cfg.customers)
        ]

        rider_tasks = [asyncio.create_task(r.run(), name=r.name) for r in riders]

        # Let riders reach the GEO index before the first booking, or delivery #1
        # always eats a radius-widening backoff.
        await asyncio.sleep(cfg.rider_start_delay_s)
        for task in rider_tasks:
            if task.done() and task.exception():
                raise task.exception()  # type: ignore[misc]

        log.info("%d rider(s) online; releasing %d sender(s)", len(riders), len(senders))
        sender_tasks = [asyncio.create_task(s.run(), name=s.name) for s in senders]

        try:
            await asyncio.gather(*sender_tasks)
        finally:
            # Senders only return once their deliveries hit a terminal status, so
            # by here no rider is mid-job and stopping them is clean.
            for rider in riders:
                rider.stop()
            await asyncio.gather(*rider_tasks, return_exceptions=True)

    finally:
        await api_session.close()
        await osrm_session.close()

    print(
        metrics.summary(
            osrm_calls=osrm.calls,
            osrm_cache_hits=osrm.cache_hits,
            osrm_fallbacks=osrm.fallbacks,
        )
    )
    return 1 if metrics.violations() else 0


def parse_args(argv: list[str] | None = None) -> tuple[Config, bool]:
    p = argparse.ArgumentParser(prog="simulator", description=__doc__)
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--drivers", type=int, default=5)
    p.add_argument("--customers", type=int, default=2)
    p.add_argument("--deliveries-per-customer", type=int, default=1)
    p.add_argument("--tick", type=float, default=1.0, help="seconds between GPS updates")
    p.add_argument("--speed-kmh", type=float, default=25.0)
    p.add_argument("--time-scale", type=float, default=10.0, help="wall-clock compression")
    p.add_argument("--decline-prob", type=float, default=0.0, help="1.0 forces the expiry path")
    p.add_argument(
        "--accept-delay", type=float, default=0.0,
        help="stall before accepting; >15s forces 409s on lapsed offers",
    )
    p.add_argument("--bbox", choices=sorted(BBOXES), default="core")
    p.add_argument("--offline", action="store_true", help="straight lines, no OSRM calls")
    p.add_argument("--clustered", action="store_true", help="stack riders to force accept races")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("-v", "--verbose", action="store_true")
    a = p.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if a.verbose else logging.INFO,
        format="%(asctime)s  %(name)-10s %(message)s",
        datefmt="%H:%M:%S",
    )

    cfg = Config(
        base_url=a.base_url,
        drivers=a.drivers,
        customers=a.customers,
        deliveries_per_customer=a.deliveries_per_customer,
        tick_s=a.tick,
        speed_kmh=a.speed_kmh,
        time_scale=a.time_scale,
        decline_prob=a.decline_prob,
        accept_delay_s=a.accept_delay,
        offline=a.offline,
        seed=a.seed,
        bbox=BBOXES[a.bbox],
    )
    return cfg, a.clustered


def main() -> int:
    cfg, clustered = parse_args()
    try:
        return asyncio.run(simulate(cfg, clustered))
    except PreflightError as exc:
        print(f"\nPREFLIGHT FAILED\n{exc}\n", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
