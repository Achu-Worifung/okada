# Soma — Architecture & Status

Soma is a peer-to-peer okada (motorbike) **package delivery** app: a **sender** books a
courier, the platform **matches a nearby rider**, and both sides track the job live.

This document covers the **system architecture**, **what is built**, and **what remains**.
It reflects the state after the dispatch-pipeline work was merged to `master`.

- Product intent & flows: [`PRODUCT.md`](PRODUCT.md)
- Visual/design system: [`DESIGN.md`](DESIGN.md)
- Quick start & repo intro: [`README.md`](README.md)

---

## 1. System at a glance

```
                         ┌───────────────────────── Flutter app (one binary) ─────────────────────────┐
                         │  Sender mode                              Rider mode                        │
                         │  • book / quote / pay                     • go online (5s GPS heartbeat)     │
                         │  • live tracking map                      • offer sheet (accept/decline)     │
                         │  • nearby okada dots                      • active job (advance status)      │
                         └──────────┬───────────────────────────────────────┬────────────────────────-─┘
                          REST (Dio)│  WebSocket (status + rider GPS)        │ WebSocket (offers)  + FCM
                                    ▼                                        ▼
            ┌───────────────────────────────── FastAPI (async) ──────────────────────────────────┐
            │  auth · users · places · pricing · deliveries · payments · riders · tracking ·      │
            │  dispatch · notifications          (each module: router / service / repository)     │
            └───────┬───────────────────────────┬───────────────────────────┬────────────────────┘
                    │ SQLAlchemy(async)          │ enqueue / pub-sub / GEO   │ providers
                    ▼                            ▼                           ▼
             ┌────────────┐              ┌───────────────┐         ┌──────────────────────────┐
             │ PostgreSQL │              │     Redis     │         │ Google Maps / Photon+OSRM│
             │ (durable)  │              │  broker · GEO │         │ Paystack · Twilio · FCM  │
             └────────────┘              │  pub/sub·offer│         └──────────────────────────┘
                                         └───────┬───────┘
                                     broker/results│  pub/sub + GEO
                                         ┌─────────▼──────────┐
                                         │  Celery worker(s)  │  dispatch_delivery / dispatch_timeout
                                         │  Celery beat       │  reap_stale_riders (30s), scheduled ETAs
                                         │  Flower (:5555)    │  monitoring
                                         └────────────────────┘
```

**Stack**

| Layer     | Technology |
|-----------|-----------|
| Backend   | Python 3.12 · FastAPI (async) · SQLAlchemy 2.0 (asyncpg) · Alembic · Pydantic |
| Jobs      | Celery 5 (Redis broker/result) · Celery beat · Flower |
| Realtime + geo | Redis 7 — pub/sub, GEO index, presence/offer TTL keys |
| Datastore | PostgreSQL 16 |
| Mobile    | Flutter · Riverpod (state + DI) · go_router · Dio · web_socket_channel · google_maps_flutter |
| Providers | Google Maps / Photon+OSRM (geo) · Paystack (payments) · Twilio Verify (OTP) · Firebase Cloud Messaging (push) |

Everything but Postgres/Redis has a **fake provider** selected by `providers_live=false`, so the
app and the whole test suite run offline with no external keys.

---

## 2. The dispatch pipeline (the core of this work)

A delivery's **public** status stays `pending` while a rider is being found. All the
offer/candidate bookkeeping lives in **Redis**, not in the delivery row.

```
POST /deliveries ──► create() persists PENDING ──► enqueue dispatch_delivery(id)
                                                    (eta = scheduled_at if scheduled)

dispatch_delivery(id):                              # Celery task, idempotent
  load delivery; if not PENDING → stop
  if age > deadline → transition PENDING→EXPIRED, notify sender, stop
  candidates = GEOSEARCH riders:geo near pickup, radius R, minus dispatch:{id}:tried
  if none:
      widen R (step, capped) ; re-enqueue after backoff
  else:
      offer:{id} = nearest rider  EX offer_timeout          # atomic single-winner
      publish offer → rider:{user_id} channel  +  FCM push
      schedule dispatch_timeout(id, rider)  after offer_timeout

rider ACCEPTS  → POST /riders/offers/{id}/accept
      atomically claim offer (WATCH/MULTI) → assign rider_id
      PENDING→ACCEPTED (+ event, broadcast, sender push) → clear offer state

rider DECLINES → POST /riders/offers/{id}/decline
      add rider to tried → re-enqueue dispatch_delivery(id) now

dispatch_timeout(id, rider):
      if offer still outstanding → mark tried → re-enqueue dispatch_delivery(id)
```

**Why it's robust:** every task guards on current status (safe to retry / at-least-once);
the offer claim is an atomic Redis `WATCH/MULTI` so exactly one rider wins; the DB
`DELIVERY_TRANSITIONS` table rejects any double-assign; Celery `autoretry` + capped backoff
covers transient Redis/DB blips; riders who come online *after* dispatch started are picked up
by the widening re-enqueue loop.

**Async-in-Celery:** each worker process keeps one long-lived asyncio loop and runs tasks on it
via `run_async` (`app/core/celery_app.py`), so tasks reuse the existing async repositories with
no duplicated sync data layer.

---

## 3. Realtime & Redis data model

| Purpose | Mechanism | Keys / channels |
|---|---|---|
| Celery transport | Redis broker + result backend | db 1 / db 2 of `REDIS_URL` |
| Sender live updates | Redis **pub/sub** (fan-out across workers) | `delivery:{id}` |
| Rider job offers | Redis **pub/sub** | `rider:{user_id}` |
| Driver positions + "nearby" | Redis **GEO** | `riders:geo` (sorted set) |
| Rider presence (auto-expire) | TTL key, refreshed by heartbeat | `rider:{user_id}:online` |
| In-flight offer | TTL key, atomic claim | `offer:{delivery_id}` |
| Dispatch bookkeeping | set + value | `dispatch:{id}:tried`, `dispatch:{id}:radius` |

The broadcaster (`app/modules/tracking/broadcaster.py`) has two interchangeable
implementations behind one interface — `RedisBroadcaster` (production, cross-process) and
`InMemoryBroadcaster` (fallback/tests) — so services and the WebSocket endpoints are
unaware which is live.

**WebSocket channels** (JWT via `?token=`):

| Channel | Direction | Frames |
|---|---|---|
| `GET /api/v1/track/{delivery_id}` | server → sender | `{type:"event", status,…}` history + live; `{type:"location", lat,lng}` from the rider's heartbeat |
| `GET /api/v1/ws/rider` | server → rider | `{type:"offer", delivery_id, pickup, dropoff, total_fare, expires_in_s,…}` |

---

## 4. Persistence (PostgreSQL)

Tables (Alembic migrations `0001`–`0004`):

- `users` — phone-only accounts, `role` (sender/rider).
- `deliveries` — the **trip** aggregate: one pickup, one rider, **frozen aggregate fare**,
  `status`, `payment_status`, nullable `rider_id`.
- `packages` — one row per item on a trip (multi-package support): its own drop-off, recipient,
  `package_size`, leg `fare`, a short `tracking_code`, and its own `status`
  (`pending → in_transit → delivered`) so each item is tracked independently — "Amazon style" —
  within one okada run. `sequence` orders the stops.
- `delivery_events` — append-only trip-level lifecycle timeline (powers WS replay).
- `riders` — availability + last-known location (live truth is Redis GEO).
- `payments` — one row per payment attempt.
- `saved_places` — a user's saved/recent addresses.
- `device_tokens` — FCM push tokens per (user, device).

`DeliveryStatus` (trip-level): `pending → accepted → picked_up → in_transit → delivered`, plus
terminal `cancelled` and `expired` (no rider found). Allowed transitions are the single source of
truth in `app/modules/enums.py::DELIVERY_TRANSITIONS`. Picking up bulk-flips every package to
`in_transit`; the trip only reaches `delivered` once every package has been delivered
individually (`PACKAGE_TRANSITIONS`) — see `DeliveryService.deliver_package`.

Geo lat/lng are plain floats (no PostGIS) — proximity is answered by Redis GEO, not the DB.

---

## 5. Module / feature map

**Backend** (`backend/app/modules/`)

| Module | Responsibility |
|---|---|
| `auth`, `users` | phone/OTP login, JWT, profile & role |
| `places`, `pricing` | autocomplete/resolve/route (geo provider), fare quotes |
| `deliveries` | booking + lifecycle transitions + event broadcasting |
| `payments` | cash / Paystack charge records |
| `riders` | presence, location heartbeat, **nearby**, offer accept/decline, rider status transitions |
| `tracking` | WebSocket endpoints + broadcaster |
| `dispatch` | matching state machine, offer store, Celery tasks, dispatcher |
| `notifications` | FCM sender, device tokens, `Notifier` wired into delivery + dispatch |

Providers live in `backend/app/providers/` (`maps`, `payments_paystack`, `sms`), each a Protocol
with fake + live implementations chosen by config.

**Mobile** (`mobile/lib/features/`) — feature-first clean architecture (`data`/`domain`/`presentation`):

| Feature | Notable pieces |
|---|---|
| `auth`, `onboarding` | OTP login, permission onboarding |
| `home` | map + **nearby okada dots** (`nearby_riders_api`, polling provider) |
| `booking` | route → package → schedule → confirm/pay |
| `tracking` | live status + **real rider GPS** marker |
| `rider` | online toggle + heartbeat, **offer sheet (countdown)**, **active job** screen |
| `account`, `activity` | profile / role switch, delivery history |
| `core/notifications` | `PushService` (FCM token registration + refresh) |

Shared `SomaMap` (`mobile/lib/shared/widgets/soma_map.dart`) renders pickup/dropoff, the road
route, the assigned rider (real GPS, animated), and the ambient nearby-rider dots.

---

## 6. What's done ✅

**Backend**
- [x] Redis + Celery foundation (worker, beat, Flower) via `docker-compose.yml`; per-worker async loop.
- [x] Redis pub/sub broadcaster (cross-process realtime), in-memory fallback for tests.
- [x] Rider presence + location heartbeat + `GET /riders/nearby` (Redis GEO).
- [x] Full dispatch state machine: offer → timeout → widen → `EXPIRED`; atomic single-winner accept.
- [x] `POST /riders/offers/{id}/accept|decline`, rider offer WS `/ws/rider`.
- [x] `create()` enqueues dispatch, honoring `scheduled_at` as the Celery ETA.
- [x] Live rider GPS pushed to the sender's tracking channel from the heartbeat.
- [x] FCM push (offer → rider, every status change → sender); no-op when unconfigured.
- [x] Rider-authorized status transitions; demo `POST /deliveries/{id}/status` gated to debug.
- [x] Migrations `0002` (expired), `0003` (device_tokens).
- [x] **38 tests green** (dispatch, notifications, tracking, deliveries) on `fakeredis` + SQLite.

**Mobile**
- [x] Nearby okada dots on the home map (6s polling, animated).
- [x] Live rider GPS marker on tracking (falls back to status-lerp until first fix).
- [x] Firebase init + `PushService` token registration/refresh (both modes).
- [x] **Rider UI**: go online/offline + GPS heartbeat, countdown offer sheet, active-job screen
      (confirm pickup → start delivery → complete).
- [x] `EXPIRED` handled app-wide ("No rider found" on tracking + activity).
- [x] `flutter analyze` clean.

---

## 7. What's left ⏳

**Verification / release**
- [ ] **Device/hardware smoke test** — FCM delivery, the Android Firebase build, and the
      offer-sheet → accept → job handoff have only been checked via `flutter analyze`.
- [ ] Add the debug **SHA-1** to the Firebase Android app (needed for phone-auth / App Check).
- [ ] No Flutter widget/integration tests yet; backend has no load test of dispatch under contention.

**Functional gaps**
- [ ] **Rider job re-hydration:** the active-job screen receives the `Delivery` via router `extra`;
      a cold restart mid-job can't refetch it (the sender-only `GET /deliveries/{id}` 403s a rider).
      → add a rider-scoped `GET /riders/deliveries/{id}` (or `/riders/active`).
- [ ] **Cancellation doesn't reach the assigned rider:** sender cancel notifies the sender and frees
      the row, but the rider's job screen/WS isn't told. → push a cancel to the `rider:{id}` channel.
- [ ] **Offer replay on reconnect:** a rider who connects to `/ws/rider` a moment late misses the
      in-flight offer (recovered only by the next dispatch). → replay the active offer on connect.
- [ ] **Rider earnings & history**, and **persisted ratings** (the star rating is captured locally only).
- [ ] **Nearby privacy:** positions are returned exact; consider jitter/snapping before exposing riders.
- [ ] **Scheduled deliveries:** enqueued with an ETA but not surfaced/managed in the sender UI.

**Platform / hardening**
- [ ] **Payments reconciliation:** no Paystack webhook — card/MoMo status is only what `charge()`
      returns at create; async confirmation isn't handled.
- [ ] **Rate limiting / abuse controls**, request/trace metrics, and structured error alerting.
- [ ] **ETA quality:** currently distance ÷ a fixed average speed; no traffic/routing ETA.
- [ ] **Multi-region / scale:** single Redis; fine for one region — revisit if sharding riders by city.

---

## 8. Running it locally

```bash
# Full stack: postgres + redis + api + celery worker + beat + flower(:5555)
cd backend && docker-compose up

# Backend tests (offline: fakeredis + SQLite + fake providers)
cd backend && .venv/Scripts/python.exe -m pytest        # 38 passing

# Mobile
cd mobile && flutter run \
  --dart-define=API_BASE_URL=http://localhost:8000/api/v1 \
  --dart-define=WS_BASE_URL=ws://localhost:8000/api/v1 \
  --dart-define=MAP_SDK_API=<google-maps-key>
```

**Config** (`backend/.env`, see `.env.example`): `REDIS_URL` enables the pipeline (unset →
single-worker, no dispatch); `FCM_CREDENTIALS_FILE` points at the service-account JSON in
`backend/secrets/` (gitignored); dispatch tuning via `DISPATCH_*` vars.

**Firebase:** project `okada-4abf5`. `mobile/android/app/google-services.json` (gitignored) must
contain a client for the app's `applicationId`; the service-account key lives in `backend/secrets/`.

---

## 9. Key request/endpoint reference

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /deliveries` | sender | book — one pickup + one or more `packages` (prices each leg, persists, enqueues dispatch) |
| `GET /deliveries` · `GET /deliveries/{id}` | sender | list / detail (sender-scoped), each with its `packages[]` and per-item `stops_away` |
| `GET /deliveries/{id}/packages/{package_id}` | sender | one package's detail |
| `POST /deliveries/{id}/cancel` | sender | cancel (until picked up) |
| `POST /riders/online` · `POST /riders/location` | rider | availability + GPS heartbeat |
| `GET /riders/nearby` | any | ambient nearby riders for the home map |
| `POST /riders/offers/{id}/accept` · `/decline` | rider | respond to an offer |
| `POST /riders/deliveries/{id}/status` | assigned rider | advance accepted→picked_up (bulk-flips packages to in_transit) |
| `POST /riders/deliveries/{id}/packages/{package_id}/status` | assigned rider | mark one package delivered; trip auto-completes once all are |
| `POST /devices/register` | any | register an FCM token |
| `WS /track/{id}` · `WS /ws/rider` | sender · rider | live status+GPS+per-package `package_event`s · offers |
