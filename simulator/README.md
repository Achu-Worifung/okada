# OkadaDrop marketplace simulator

Drives the real backend with concurrent riders and senders over the real HTTP +
WebSocket wire protocol. Riders move along real OSRM street routes in Accra and
heartbeat their GPS; senders book packages and watch them on the tracking socket.

It exists to close the gap named in `ARCHITECTURE.md`: *"backend has no load test
of dispatch under contention."* It drives the production endpoints, not the
`POST /deliveries/{id}/status` debug shim, so what passes here is what production
does.

## Preflight — dispatch is off by default

`backend/.env` has **no `REDIS_URL`**. Without it `redis_enabled()` is false, the
app binds `NullDispatcher`, and every dispatch is silently dropped: deliveries are
created, the API returns 201, and no rider is ever offered a job. Offers are also
published from the Celery worker but consumed by the WebSocket in the API process,
so Redis pub/sub is what carries them across.

`run.py` checks this before doing anything and exits 2 with instructions.

The easy way to satisfy it:

```bash
cd backend && docker compose up          # postgres, redis, api, worker, beat, flower
```

The compose file overrides `DATABASE_URL` and `REDIS_URL` per service, so it works
regardless of `.env`. By hand you need all four: `REDIS_URL` set, Redis running, a
Celery **worker**, and Celery **beat** (beat reaps riders whose presence lapsed).

## Install and run

```bash
python -m venv simulator/.venv
simulator/.venv/Scripts/python -m pip install -r simulator/requirements.txt   # POSIX: .venv/bin/python

python -m simulator.run --drivers 5 --customers 2
```

Exit code is `0` when every invariant held, `1` on a violation, `2` on preflight
failure.

### Useful invocations

| Command | What it exercises |
|---|---|
| `--drivers 1 --customers 1 --offline` | Smallest happy path, no OSRM. Start here. |
| `--drivers 5 --customers 2` | The default load shape, real routes. |
| `--accept-delay 16` | Rider accepts a **lapsed** offer → `claim_offer` must return 409. |
| `--decline-prob 1.0` | Every rider declines → re-dispatch → widen → `expired`. |
| `--bbox wide` | Pickups beyond the 8km dispatch ceiling → nothing matches, on purpose. |
| `--clustered` | All riders on one point, equidistant from every pickup. |
| `--offline` | Straight lines instead of OSRM. Deterministic; isolates simulator bugs. |

`--tick` sets the GPS update interval; `--time-scale` compresses wall clock (a
real 5km leg takes 12 minutes at 25 km/h, which is useless for a test).

## What the backend forces on the design

These are not preferences. They are constraints read out of the backend, and
`config.py` mirrors them.

**Riders cannot stream GPS over WebSocket.** Both WS endpoints only ever
`send_json` — `track_delivery` and `rider_stream` never call `receive()`. GPS goes
**up** over `POST /riders/location`; offers come **down** over `WS /ws/rider`;
events and the rider's live position go down to the sender over
`WS /track/{delivery_id}`. Each rider therefore runs an HTTP heartbeat *and* a WS
read-loop concurrently.

**The 15s presence TTL is not negotiable.** Each heartbeat refreshes
`rider:{id}:online` with a 15s expiry, and `nearby()` deletes GEO members whose key
lapsed. So the heartbeat runs on its own fixed 4s clock, decoupled from the
movement tick — which is why `--tick` is free to be anything.

**Geography must fit inside `DISPATCH_RADIUS_MAX_KM`.** Dispatch starts at a 2km
radius and widens to 8km. `ACCRA_CORE` is a 0.05° square (~7.8km corner to corner),
so any rider can reach any pickup. `--bbox wide` deliberately breaks this.

**Route geometry, not route steps.** OSRM `steps` are maneuver-level and unevenly
spaced; walking them makes a rider teleport. We request
`overview=full&geometries=geojson` and interpolate along the polyline by **arc
length** against elapsed time. OSRM speaks `(lng, lat)` and the backend speaks
`(lat, lng)`; that inversion is confined to `osrm.py`.

**OSRM is a fair-use demo server.** Calls are serialised behind a semaphore, spaced
~1.1s apart, cached to `.cache/`, and fall back to a straight line on any failure.

Auth is OTP-only (dev code `000000`, live because `TWILIO_ACCOUNT_SID` is blank).
Phones are derived from the agent index, so reruns reuse users. A new account is a
`sender`; riders `PATCH /users/me {"role":"rider"}`.

## Layout

```
config.py   knobs + backend-imposed constants + Accra geography
geo.py      LatLng, haversine, arc-length interpolation along a Route
osrm.py     routing client (semaphore, disk cache, straight-line fallback)
api.py      aiohttp wrapper that decodes the {"error": {...}} envelope
metrics.py  outcome recording, invariants, summary table
agents/     base (OTP login) · rider · sender
run.py      preflight, asyncio.gather, signal handling
```

`agents/__init__.py` exports `DriverAgent`/`CustomerAgent` as aliases, but the
backend's nouns are **rider** and **sender** and the unit of work is a *delivery*,
not a ride. The classes follow the backend so field names line up.

## Reading the summary

`accept_conflicts` is the interesting one. Dispatch offers to exactly one rider at
a time (`limit=1`), so two riders never race for the same offer head-on; a 409
means a rider tried to claim an offer that had already lapsed and moved on. The
hard invariant is that **no delivery is ever accepted by two riders** — a non-empty
`INVARIANT VIOLATIONS` block fails the run.

`live GPS frames` counts `{"type":"location"}` frames the sender received. A
delivered job with zero frames means the heartbeat → broadcast path is broken.

## Known backend bugs this simulator found

Both make a delivery hang in `pending` **forever** — it cannot even expire, because
expiry is only checked inside `dispatch()`.

1. **Dispatch races the booking transaction.** `DeliveryService.create` calls
   `enqueue_dispatch` (`deliveries/service.py:99`) inside the request transaction,
   but `get_session` commits in its teardown (`database.py:69`). An idle worker
   picks the task up in ~5ms, opens a fresh session, reads `None`, and returns
   silently. Measured at **3 of 10** bookings on this machine.
   *Fix:* enqueue after commit — a SQLAlchemy `after_commit` hook, an outbox, or
   commit explicitly before enqueueing.

2. **The offer TTL equals the timeout countdown.** `create_offer(..., ttl_s=15)`
   and `schedule_timeout(..., countdown=15)` use the same
   `DISPATCH_OFFER_TIMEOUT_S`. The Redis key expires ~30ms *before* the Celery task
   runs, so `handle_timeout` sees `get_offer() -> None`, takes its early return
   (`dispatch/service.py:108`), and never calls `add_tried` or re-dispatches. Any
   rider who simply ignores an offer strands the delivery permanently.
   *Fix:* give the offer key some slack (`ttl_s = timeout + grace`), or key the
   timeout on a stored offer record rather than the expiring key.

The unit tests miss both: they call `handle_timeout` directly while the key is
alive, and use a recording dispatcher instead of a real worker racing a real
commit. Reproduce with `--drivers 3 --customers 1 --offline --accept-delay 16`.
