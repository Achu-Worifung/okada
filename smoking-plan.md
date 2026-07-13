# Plan: `simulator/` — two-sided marketplace load & behaviour simulator

## Context

Okada (internally "Soma Delivery") is a package-delivery marketplace for Accra: FastAPI backend, Flutter app, dispatch via Celery + Redis GEO. As sole developer there is no way to exercise the two-sided flow — the mobile app can only act as one user at a time, and `ARCHITECTURE.md:218` explicitly records the gap: *"backend has no load test of dispatch under contention."*

The goal is a standalone `simulator/` package that drives N riders and M senders concurrently through the **real** HTTP + WebSocket wire protocol, moving riders along **real OSRM street routes** in Accra, so that dispatch, Redis GEO proximity, offer contention, presence TTL expiry, and the delivery state machine are all exercised end-to-end.

**Scope note:** this is a black-box client. It changes no backend code. The one exception is a config fix (see Blocker 1) which is a `.env` line, not a code change.

---

## Findings that change the original spec

I mapped the backend before planning. Five requirements as written cannot work against this codebase. These are the substance of the plan.

### Blocker 1 — Dispatch is currently inert. Nothing will match.

`backend/.env` has no `REDIS_URL` (only `.env.example:22` does). `redis_enabled()` (`app/core/redis.py:19`) therefore returns false and the app binds `NullDispatcher` (`app/modules/dispatch/dispatcher.py:60`), which silently drops every dispatch. Deliveries are created `pending` and stay `pending` forever — no offer is ever published, and no rider is ever contacted.

Worse, the offer is published from the **Celery worker process** but the rider's WebSocket is subscribed in the **API process**. The in-memory broadcaster used in the no-Redis path cannot cross processes. Redis pub/sub is what carries the offer between them.

**Required preflight, all four:** `REDIS_URL=redis://localhost:6379/0` in `backend/.env`; a running Redis; `celery -A app.core.celery_app worker`; `celery -A app.core.celery_app beat` (beat runs `reap_stale_riders` every 30s). `docker-compose.yml` in `backend/` already provides all of this. The simulator must **assert this at startup** rather than hanging — see the preflight check below.

### Blocker 2 — Drivers cannot stream GPS over WebSocket. The spec inverts the data flow.

Both WS endpoints are **server→client only**. `track_delivery` and `rider_stream` (`app/modules/tracking/router.py:69-75`, `:99-105`) each sit in a `while True: await queue.get(); await websocket.send_json(...)` loop. Neither ever calls `receive()`. A rider that sends GPS frames into `/ws/rider` would be writing into a socket nobody reads.

The actual protocol is the reverse of what the spec assumes:

| Direction | Transport | Endpoint |
|---|---|---|
| Rider GPS **up** | HTTP POST | `POST /api/v1/riders/location` → `204` |
| Offer **down** to rider | WebSocket | `WS /api/v1/ws/rider?token=` |
| Events + rider GPS **down** to sender | WebSocket | `WS /api/v1/track/{delivery_id}?token=` |

So the "or HTTP if WebSockets aren't configured yet" fallback in the spec is not a fallback — **HTTP POST is the only GPS path**, and WebSockets are mandatory (not optional) for receiving offers. The simulator needs both simultaneously per rider: a WS read-loop task for offers, and an HTTP heartbeat task for position.

Note `POST /riders/location` (`app/modules/riders/router.py:73-84`) does double duty: it always refreshes Redis GEO presence, and *if the rider has an active delivery* it also republishes the position onto the sender's tracking channel as `{"type":"location", ...}`. One call, two effects.

### Blocker 3 — The 15s presence TTL constrains the "configurable time delay".

`RIDER_PRESENCE_TTL_S=15`. Each heartbeat sets `rider:{user_id}:online` with a 15s expiry (`location_store.py:53`). `nearby()` presence-filters and **actively deletes** GEO members whose key lapsed (`location_store.py:93-94`), and beat's reaper does the same every 30s.

A naive `await asyncio.sleep(movement_delay)` between GPS posts means any `movement_delay >= 15` makes the rider vanish from the geo index between ticks and become permanently undispatchable. The spec's "configurable time delay" is therefore not freely configurable.

**Fix:** decouple the two clocks. Run a **heartbeat task** at a fixed `HEARTBEAT_S = 4.0` (matching the docstring's "every ~4–5s"), independent of the simulated movement tick. Movement updates an in-memory `self.position`; the heartbeat posts whatever `self.position` currently is. Movement cadence then becomes a free parameter, and presence is never at risk.

### Blocker 4 — OSRM `steps` are the wrong geometry, and the coordinate order is swapped.

The spec says "iterate through the OSRM route steps". Steps are *maneuver-level* ("turn left onto Oxford St") — a handful of unevenly-spaced points per route. Iterating them yields a driver that teleports 800m, then 40m, then 1.2km. Movement would not resemble driving and the GEO index would see wild jumps.

Request `overview=full&geometries=geojson` and use `routes[0].geometry.coordinates` — the full densified polyline. Then **interpolate along it by arc length**, not by index: given a target speed (say 25 km/h, matching `_AVG_SPEED_KMH` in `location_store.py:23`) and elapsed wall-clock time, walk the polyline to the point at distance `speed × elapsed`. This yields smooth, time-accurate motion at any tick rate, and lets the tick rate be tuned without changing apparent speed.

**And:** OSRM returns and accepts `lng,lat`. The backend takes `lat,lng` everywhere (`{"lat":…, "lng":…}`). This is the single most likely bug in the whole simulator. Isolate it: the OSRM client is the only module allowed to see `(lng, lat)` tuples, and it converts at its boundary. Everything else passes a `LatLng` dataclass.

### Blocker 5 — Public OSRM is rate-limited; and random Accra coords won't match.

`router.project-osrm.org` is a demo server with a fair-use policy (~1 req/s, no bulk). Five drivers × two legs each × repeated runs will get throttled or banned.

- Gate all OSRM calls behind an `asyncio.Semaphore(1)` plus a small inter-request delay.
- Cache routes on disk keyed by rounded (5dp) origin/dest — reruns then cost zero OSRM calls.
- **Fall back to a straight-line interpolated path** on any OSRM failure, so a simulation never dies because a third-party demo server is down. This also gives an offline mode.

Separately, the geography must cooperate with dispatch. Dispatch starts at `DISPATCH_RADIUS_KM=2.0`, widens by 2km per retry to `DISPATCH_RADIUS_MAX_KM=8.0`, and expires the delivery at `DISPATCH_DEADLINE_S=180`. A bounding box spanning all of Greater Accra (~28km) with uniformly random pickups and random driver spawns will frequently place every driver >8km from a pickup ⇒ zero matches, and after 180s everything flips to `expired`. Use a **tight bbox** (`lat 5.55–5.65, lng -0.25 to -0.10`, roughly Osu ↔ East Legon ↔ Spintex — the area the fake maps provider already uses) and spawn drivers from a fixed list of Accra landmarks inside it. Make the bbox a config knob so "no match / expiry" can be deliberately provoked as its own scenario.

### Smaller corrections

- **Vocabulary.** The domain has no "driver"/"customer"/"ride". `UserRole` is `sender` | `rider` (`app/modules/enums.py:11`), and the unit of work is a *delivery*. I'll name the classes `RiderAgent` / `SenderAgent` and alias `DriverAgent = RiderAgent` in `__init__.py` so the spec's vocabulary still imports. Fighting the backend's nouns will cause bugs at every field name.
- **Auth is OTP-only, no registration.** `POST /auth/otp/request {phone}` then `POST /auth/otp/verify {phone, code:"000000"}` → `access_token`. First verify auto-creates the user as a **`sender`** (`app/modules/users/service.py:17`). The dev code `000000` (`app/providers/sms/fake.py:8`) is active because `TWILIO_ACCOUNT_SID` is blank even though `PROVIDERS_LIVE=true` (`app/providers/sms/factory.py:10-17`). Phone must match `^\+\d{8,15}$` — allocate `+2332410000NN` per agent, deterministic so reruns reuse users.
- **Riders must flip role.** `PATCH /users/me {"role":"rider"}`. I checked: `/riders/*` does not actually *enforce* role, but leaving sim riders as `sender` makes DB inspection during debugging actively misleading.
- **Accept within 15s.** `DISPATCH_OFFER_TIMEOUT_S=15`. The rider's WS handler must POST accept promptly; a `decline_probability` knob should exercise the re-dispatch path (`dispatch/service.py:127`).
- **`pending → accepted` is not a status call.** It happens *only* via `POST /riders/offers/{id}/accept`. The rider then advances `picked_up → in_transit → delivered` via `POST /riders/deliveries/{id}/status`. Legal transitions are enforced (`enums.py:35`); illegal ones return 409.
- **Do not send `heading`/`speed`/`accuracy`.** `RiderLocationUpdate` is `{lat, lng}` only (`app/modules/riders/schemas.py:26`). Extra fields are ignored, never consumed.
- **`websockets` 16.0** is what's installed. `websockets.connect` is the deprecated legacy path; use `from websockets.asyncio.client import connect`.
- **`payment_method: "cash"`** — keeps payments `pending` and avoids the paystack path entirely.
- The spec asks for `aiohttp`; the backend already depends on `httpx`. The simulator is standalone with its own `requirements.txt`, so `aiohttp` is fine and I'll honour it.

---

## Recommendation to add: a metrics collector

This is the piece the spec omits and the reason the simulator is worth building. Driving traffic proves nothing unless outcomes are recorded. `ARCHITECTURE.md:218` names contention as untested; contention is precisely what 5 riders + 2 senders produces.

A `Metrics` collector accumulating per-delivery timings, printed as a summary table on shutdown:

- `time_to_first_offer` — `POST /deliveries` → offer frame on a rider's WS. Isolates Celery+GEO latency.
- `time_to_accept`, `time_to_delivered` — end-to-end funnel.
- `offers_sent / accepted / declined / timed_out` — does the re-dispatch path fire correctly?
- `accept_conflicts` — count of 409s from `claim_offer`'s WATCH/MULTI. **This is the money metric: it must be ≥1 under contention and must never double-assign a delivery.** Prove the atomicity claim in `dispatch/service.py:119` rather than trusting it.
- `deliveries_expired` — should be 0 in the happy-path scenario.
- `radius_widenings` inferred from offer latency > `DISPATCH_RETRY_BACKOFF_S`.

Non-zero exit code if any invariant breaks (a delivery assigned to two riders; a delivery stuck `pending` past the deadline). That turns the simulator into something CI can run.

---

## File layout

```
simulator/
  README.md              # how to run, incl. the Redis/Celery preflight
  requirements.txt       # aiohttp, websockets>=14, python-dotenv
  config.py              # dataclass Config, env-var overrides, Accra bbox + landmarks
  geo.py                 # LatLng, haversine, interpolate_along_path, random_point_in_bbox
  osrm.py                # OsrmClient: semaphore + disk cache + straight-line fallback
  api.py                 # ApiClient: thin aiohttp wrapper, auth, error envelope decoding
  metrics.py             # Metrics collector + invariant assertions + summary table
  agents/
    __init__.py          # DriverAgent = RiderAgent, CustomerAgent = SenderAgent aliases
    base.py              # Agent: OTP login, token, aiohttp session lifecycle
    rider.py             # RiderAgent
    sender.py            # SenderAgent
  run.py                 # argparse + preflight + asyncio.gather
```

### `geo.py`

`LatLng` frozen dataclass. `haversine_km(a, b)`. `path_length_km(points)`. `interpolate_along_path(points, distance_km) -> LatLng` — the arc-length walk from Blocker 4. `random_point_in_bbox(rng, bbox)`. Seed the RNG from config for reproducible runs.

### `osrm.py`

```
GET https://router.project-osrm.org/route/v1/driving/{lng1},{lat1};{lng2},{lat2}
    ?overview=full&geometries=geojson
```
Returns `list[LatLng]`. `asyncio.Semaphore(1)` + ~1.1s spacing. Disk cache under `simulator/.cache/` keyed by SHA of rounded coords. On any exception or `code != "Ok"`, log a warning and return a straight-line interpolation between the endpoints (~50 points). `--offline` flag skips OSRM entirely. **This module is the only place `(lng, lat)` ordering exists.**

### `agents/base.py`

`async def login(self)`: POST `/auth/otp/request`, POST `/auth/otp/verify` with `code="000000"`, store `access_token` + `user_id` (the `sub` claim / `user.id` — it is also the rider's GEO member key and WS channel key). Auth header on every subsequent call. Decode the `{"error": {"code","message","details"}}` envelope on failure into a readable exception.

### `agents/rider.py` — `RiderAgent`

Lifecycle:
1. `login()` → `PATCH /users/me {"role":"rider"}`.
2. `POST /riders/online {is_online: true, current_lat, current_lng}` (spawn landmark).
3. Launch **three** concurrent tasks under a `TaskGroup`:
   - **heartbeat loop** — every `HEARTBEAT_S=4.0`, `POST /riders/location {lat, lng}` from `self.position`. Runs for the agent's entire life, on and off job.
   - **offer listener** — `connect(ws://…/ws/rider?token=…)`, read `{"type":"offer", …}` frames. Per `decline_probability`, either `POST /riders/offers/{id}/decline` or `POST /riders/offers/{id}/accept`. Handle `409 conflict` as an expected outcome under contention — record it, do not crash.
   - **movement driver** — idle until a job is won.
4. On accept, run the job as **two OSRM legs**:
   - leg A: `self.position → pickup`; on arrival `POST /riders/deliveries/{id}/status {"status":"picked_up", lat, lng}`
   - leg B: `pickup → dropoff`; on arrival `"in_transit"` then `"delivered"`
   
   (`in_transit` immediately after `picked_up` is required by the transition table — `picked_up → in_transit → delivered`; there is no `picked_up → delivered` edge.)
   
   Movement = `while travelled < leg_length: travelled += speed_kmh * tick / 3600; self.position = interpolate_along_path(leg, travelled); await asyncio.sleep(tick)`. The heartbeat task publishes it; the sender's tracking WS receives it as `{"type":"location"}`.
5. Return to idle, remain online for the next offer.
6. On shutdown (`finally`): `POST /riders/online {is_online: false}` so the GEO set is left clean.

### `agents/sender.py` — `SenderAgent`

Loop `n_deliveries` times:
1. `login()` (role stays `sender`).
2. Pick pickup + dropoff from the bbox, ≥1km apart (reject-sample), address strings from the landmark list.
3. `POST /deliveries` with the full `DeliveryCreate` body (`pickup_address/lat/lng`, `dropoff_address/lat/lng`, `package_size`, `recipient_name`, `recipient_phone`, `payment_method: "cash"`). Record `t_created`.
4. Immediately `connect(ws://…/track/{id}?token=…)`. Note it **replays event history on connect**, so the `pending` event arrives even though the WS opened after creation — no race.
5. Consume until terminal: `{"type":"event"}` frames drive the metrics funnel; `{"type":"location"}` frames are the rider's live GPS (count them — zero location frames on a delivered job means the heartbeat/broadcast path is broken). Exit on `delivered` | `cancelled` | `expired`, or a timeout > `DISPATCH_DEADLINE_S + slack`.
6. Sleep a random inter-arrival gap, repeat.

### `run.py`

- `argparse`: `--drivers 5 --customers 2 --base-url --tick 1.0 --speed-kmh 25 --decline-prob 0.15 --offline --seed 42`.
- **Preflight** (this is what stops the silent-no-op failure of Blocker 1):
  1. `GET /health` → `{"status":"ok"}`, else exit with "is the API running?"
  2. `GET /api/v1/riders/nearby?lat=…&lng=…` with a throwaway token. If Redis is absent, `get_redis()` raises and this returns 500 — exit with a precise message: *"Redis is not configured. Set REDIS_URL in backend/.env and start Redis + the Celery worker & beat, or run `docker compose up` in backend/. Without it dispatch uses NullDispatcher and no offer is ever sent."*
- Spin agents up with `asyncio.gather(*riders, *senders)`. Riders start ~2s before senders so they are in the GEO index before the first `POST /deliveries` fires — otherwise delivery #1 always widens its radius.
- `SIGINT` → cancel the TaskGroup, run every agent's `finally` (riders go offline), print the metrics table.

---

## Verification

1. **Preflight, negative.** With `REDIS_URL` commented out, `python run.py` must exit non-zero with the Redis message — not hang. This is the check that makes the whole thing debuggable.
2. **Bring the stack up:** `cd backend && docker compose up` (postgres + redis + api + worker + beat + flower on :5555). Confirm `alembic upgrade head` ran.
3. **Sanity, 1×1:** `python run.py --drivers 1 --customers 1 --offline`. Expect a full funnel `pending → accepted → picked_up → in_transit → delivered`, `deliveries_expired == 0`, and `location_frames > 0` on the sender's WS. Offline mode isolates this from OSRM.
4. **Real routes:** drop `--offline`, same shape. Verify the first run populates `.cache/` and the second makes zero OSRM calls. Verify riders track streets (log a few coords, spot-check against a map).
5. **The actual target — contention:** `python run.py --drivers 5 --customers 2`, the spec's shape. Assert `accept_conflicts >= 0` and, critically, that **no delivery has two riders**. Then force the race: `--drivers 5 --customers 2` with a near-zero `--tick` and all drivers spawned on one landmark, so several are equidistant. Confirm exactly one winner per delivery and that losers get a clean 409.
6. **Re-dispatch path:** `--decline-prob 1.0`. Every rider declines; dispatch should walk the `tried` set, widen, and finally `expire` at 180s. Assert `deliveries_expired == n_deliveries` and that the sender's WS received the `expired` event.
7. **Presence expiry:** kill one rider process mid-job (`SIGKILL`); within `RIDER_PRESENCE_TTL_S=15` + one beat cycle (30s) it should leave `riders:geo`. Check with `redis-cli ZRANGE riders:geo 0 -1`.
8. **Cross-check against the existing smoke test:** `python backend/scripts/smoke_test.py` still passes — the simulator must not have left the DB in a state that breaks it.
9. `ruff check simulator/` (the repo already uses ruff).

## Out of scope

Not touching backend code. The `POST /deliveries/{id}/status` debug shim (`deliveries/router.py:99`) is deliberately **unused** — the simulator drives the real rider-authorized path so it tests what production does. Rate limiting does not exist yet (`ARCHITECTURE.md:235`), so no backoff-on-429 handling is needed, but `ApiClient` should surface a 429 loudly if one ever appears.
