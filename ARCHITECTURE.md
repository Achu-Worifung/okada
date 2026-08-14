# OkadaDrop — Architecture & Status

OkadaDrop is a peer-to-peer okada (motorbike) **package delivery** app: a **sender** books a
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
                                         │  Celery beat       │  reap_stale_riders (30s), waitlist_inactive_riders (nightly), scheduled ETAs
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
| Rider presence — live (auto-expire) | short TTL key, refreshed by heartbeat; gates the tracking dot | `rider:{user_id}:online` |
| Rider presence — offer-eligible (auto-expire) | longer TTL key, refreshed by heartbeat; gates dispatch so a backgrounded rider still gets offers for a grace window | `rider:{user_id}:available` |
| In-flight offer | TTL key, atomic claim | `offer:{delivery_id}` |
| In-flight offer, by rider (replay on `/ws/rider` connect) | TTL key, full offer payload | `rider_offer:{rider_id}` |
| Dispatch bookkeeping | set + value | `dispatch:{id}:tried`, `dispatch:{id}:radius` |

The broadcaster (`app/modules/tracking/broadcaster.py`) has two interchangeable
implementations behind one interface — `RedisBroadcaster` (production, cross-process) and
`InMemoryBroadcaster` (fallback/tests) — so services and the WebSocket endpoints are
unaware which is live.

**WebSocket channels** (JWT via `?token=`):

| Channel | Direction | Frames |
|---|---|---|
| `GET /api/v1/track/{delivery_id}` | server → sender | `{type:"event", status,…}` history + live; `{type:"location", lat,lng}` from the rider's heartbeat |
| `GET /api/v1/ws/rider` | server → rider | `{type:"offer", delivery_id, pickup, dropoff, total_fare, expires_in_s,…}` (replayed on connect if still outstanding); `{type:"cancel", delivery_id}` if the sender cancels an assigned job |

---

## 4. Persistence (PostgreSQL)

Tables (Alembic migrations `0001`–`0004`):

- `users` — phone-only accounts, `role` (sender/rider).
- `deliveries` — the job aggregate: route, package, **frozen fare**, `status`, `payment_status`,
  nullable `rider_id`, nullable `rating`/`rating_note` (sender's post-delivery rating, set once).
- `delivery_events` — append-only lifecycle timeline (powers WS replay).
- `riders` — availability + last-known location (live truth is Redis GEO).
- `payments` — one row per payment attempt.
- `saved_places` — a user's saved/recent addresses.
- `device_tokens` — FCM push tokens per (user, device).

`DeliveryStatus`: `pending → accepted → picked_up → in_transit → delivered`, plus terminal
`cancelled` and `expired` (no rider found). Allowed transitions are the single source of truth in
`app/modules/enums.py::DELIVERY_TRANSITIONS`.

Geo lat/lng are plain floats (no PostGIS) — proximity is answered by Redis GEO, not the DB.

---

## 5. Module / feature map

**Backend** (`backend/app/modules/`)

| Module | Responsibility |
|---|---|
| `auth`, `users` | phone/OTP login, JWT, profile & role |
| `places`, `pricing` | autocomplete/resolve/route (geo provider), fare quotes |
| `deliveries` | booking + lifecycle transitions + event broadcasting + ratings |
| `disputes` | sender-filed complaints about a delivery's rider; operator triage + resolve |
| `payments` | cash / Paystack charge records |
| `riders` | presence, location heartbeat, **nearby**, offer accept/decline, rider status transitions, active-job re-hydration, earnings/history |
| `tracking` | WebSocket endpoints + broadcaster |
| `dispatch` | matching state machine, offer store, Celery tasks, dispatcher |
| `notifications` | FCM sender, device tokens, `Notifier` wired into delivery + dispatch |
| `api_keys` | partner key issue/revoke, per-key rate limit, outbound webhooks |
| `developers` | self-serve partner accounts (email+password) that own those keys |
| `sellers` | self-serve store accounts (email+password, `scope=seller`) — the seller-dashboard login |
| `stores` | store profile (with a pickup location) + `StoreItem` catalog; seller CRUD + customer browse. Whether a store is trading is *derived*, never a job's output: `is_open` is the seller's master switch, `store_hours` the weekly schedule, and `Store.is_open_now` (with its SQL twin `open_now_clause`) narrows one by the other plus any `closed_until` pause |
| `orders` | marketplace order aggregate (`OrderStatus`/`ORDER_TRANSITIONS`); checkout prices items + delivery fare and charges via `payments`; marking an order **ready** spawns a store→customer `Delivery` through the existing dispatch pipeline, so order tracking reuses live delivery tracking |

Providers live in `backend/app/providers/` (`maps`, `payments_paystack`, `sms`), each a Protocol
with fake + live implementations chosen by config.

**Mobile** (`mobile/lib/features/`) — feature-first clean architecture (`data`/`domain`/`presentation`):

| Feature | Notable pieces |
|---|---|
| `auth`, `onboarding` | OTP login, permission onboarding |
| `home` | map + **nearby okada dots** (`nearby_riders_api`, polling provider) |
| `booking` | route → package → schedule → confirm/pay |
| `tracking` | live status + **real rider GPS** marker + post-delivery rating |
| `rider` | online toggle + heartbeat, **offer sheet (countdown)**, **active job** screen (auto-resumes on restart, reacts to sender cancellation), earnings/history |
| `account`, `activity` | profile / role switch, delivery history (scheduled deliveries called out distinctly) |
| `core/notifications` | `PushService` (FCM token registration + refresh) |

Shared `SomaMap` (`mobile/lib/shared/widgets/soma_map.dart`) renders pickup/dropoff, the road
route, the assigned rider (real GPS, animated), and the ambient nearby-rider dots.

---

## 6. What's done ✅

**Backend**
- [x] Redis + Celery foundation (worker, beat, Flower) via `docker-compose.yml`; per-worker async loop.
- [x] Redis pub/sub broadcaster (cross-process realtime), in-memory fallback for tests.
- [x] Rider presence + location heartbeat + `GET /riders/nearby` (Redis GEO).
- [x] **Dormant-rider waitlisting** — a nightly Celery beat sweep moves riders who haven't
      come online within `inactive_rider_max_days` (operator-tunable, 0 disables) onto the
      waitlist: it clears their `region_id` so their spot opens up for an active rider (a
      region only takes so many), and blocks them from going online until they hold a region
      again. The region they held is remembered (`waitlisted_region_id`), so a returning
      rider is auto-offered their old spot back on go-online — restored if it still has room,
      or steered to pick another (both re-check the cap and clear the flag). Not a ban (clean
      record, logged as a `waitlist` lifecycle event). Measured against a
      `riders.last_online_at` clock refreshed on go-online / go-offline / presence-reap.
- [x] Full dispatch state machine: offer → timeout → widen → `EXPIRED`; atomic single-winner accept.
- [x] `POST /riders/offers/{id}/accept|decline`, rider offer WS `/ws/rider`.
- [x] `create()` enqueues dispatch, honoring `scheduled_at` as the Celery ETA.
- [x] Live rider GPS pushed to the sender's tracking channel from the heartbeat.
- [x] FCM push (offer → rider, every status change → sender); no-op when unconfigured.
- [x] Rider-authorized status transitions; demo `POST /deliveries/{id}/status` gated to debug.
- [x] Migrations `0002` (expired), `0003` (device_tokens), `0004` (delivery rating).
- [x] **Road-distance ETA** for `GET /riders/nearby` — batched provider lookup (Google Distance
      Matrix / OSRM table, one request regardless of rider count), falling back to the
      straight-line estimate if the provider errors.
- [x] **Rider job re-hydration** — `GET /riders/deliveries/active` (rider-scoped) lets the active-job
      screen recover after a cold restart instead of relying solely on router `extra`.
- [x] **Cancellation reaches the assigned rider** — sender cancel now also pushes to the
      `rider:{id}` channel, not just the sender's tracking channel.
- [x] **Offer replay on reconnect** — a rider-keyed reverse index (`OfferStore.get_rider_offer`)
      lets `/ws/rider` replay any offer still outstanding when the rider (re)connects.
- [x] **Persisted ratings** — `POST /deliveries/{id}/rating` (sender, once per delivered order).
- [x] **Rider earnings & history** — `GET /riders/earnings`, `GET /riders/deliveries`.
- [x] **Nearby privacy** — `GET /riders/nearby` snaps returned positions to ~100m.
- [x] **54 tests green** (dispatch, notifications, tracking, deliveries, maps providers) on
      `fakeredis` + SQLite.

**Mobile**
- [x] Nearby okada dots on the home map (6s polling, animated).
- [x] Live rider GPS marker on tracking (falls back to status-lerp until first fix).
- [x] Firebase init + `PushService` token registration/refresh (both modes).
- [x] **Rider UI**: go online/offline + GPS heartbeat, countdown offer sheet, active-job screen
      (confirm pickup → start delivery → complete), auto-resume into an active job on (re)launch,
      earnings/history screen.
- [x] Rider job screen picks up sender-side cancellation live and returns to rider home.
- [x] Post-delivery star rating now submits to the backend (was local-only) and is read-only once set.
- [x] Scheduled-but-undispatched deliveries show as "Scheduled for …" in Activity, distinct from
      an in-flight search.
- [x] `EXPIRED` handled app-wide ("No rider found" on tracking + activity).

---

## 7. What's left ⏳

**Verification / release**
- [ ] **Device/hardware smoke test** — FCM delivery, the Android Firebase build, and the
      offer-sheet → accept → job handoff have only been checked via `flutter analyze`.
- [ ] Add the debug **SHA-1** to the Firebase Android app (needed for phone-auth / App Check).
- [ ] No Flutter widget/integration tests yet (this round of mobile changes could not be run
      through `flutter analyze` / on a device in this environment — verify before shipping);
      backend has no load test of dispatch under contention.

**Platform / hardening**
- [ ] **Payments reconciliation:** no Paystack webhook — card/MoMo status is only what `charge()`
      returns at create; async confirmation isn't handled.
- [ ] **Rate limiting / abuse controls**, request/trace metrics, and structured error alerting.
- [ ] **Multi-region / scale:** single Redis; fine for one region — revisit if sharding riders by city.

---

## 8. Running it locally

```bash
# Full stack: postgres + redis + api + celery worker + beat + flower(:5555)
cd backend && docker-compose up

# Backend tests (offline: fakeredis + SQLite + fake providers)
cd backend && .venv/Scripts/python.exe -m pytest        # 54 passing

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
| `POST /deliveries` | sender | book (prices, persists, enqueues dispatch) |
| `GET /deliveries` · `GET /deliveries/{id}` | sender | list / detail (sender-scoped) |
| `POST /deliveries/{id}/cancel` | sender | cancel (until picked up); also notifies an assigned rider |
| `POST /deliveries/{id}/rating` | sender | rate the rider once delivered (once each) |
| `POST /disputes` · `GET /disputes[/{id}]` | sender | open / list a dispute about a delivery's rider |
| `GET /admin/disputes[/{id}]` · `/{id}/resolve` | admin (`X-Admin-Key`) | triage disputes; resolve/dismiss, optionally banning the rider |
| `POST /admin/drivers/{id}/ban` · `/unban` | admin (`X-Admin-Key`) | ban a rider from working (blocks go-online + accept) / lift it |
| `POST /riders/online` · `POST /riders/location` | rider | availability + GPS heartbeat |
| `GET /riders/nearby` | any | ambient nearby riders for the home map (road-distance ETA, snapped position) |
| `GET /riders/deliveries/active` | rider | current in-progress job (re-hydration after a cold restart) |
| `GET /riders/deliveries` · `GET /riders/earnings` | rider | completed job history · lifetime earnings |
| `POST /riders/offers/{id}/accept` · `/decline` | rider | respond to an offer |
| `POST /riders/deliveries/{id}/status` | assigned rider | advance picked_up→delivered |
| `POST /devices/register` | any | register an FCM token |
| `WS /track/{id}` · `WS /ws/rider` | sender · rider | live status+GPS · offers (replayed on connect) + cancel notices |
| `GET /track/{id}/public` | anyone holding the link | PII-redacted progress, route, per-drop ETAs, and the rider's live position while the trip is in flight — polled by the web tracking page |
| `POST /partner/deliveries` · `GET /partner/deliveries[/{id}]` · `/cancel` | partner (API key) | programmatic booking/tracking for external businesses |
| `POST /partner/quotes` · `GET`/`PUT /partner/webhook` | partner (API key) | fare quote · configure the status-callback URL |
| `POST /developer/register` · `/login` | public | self-serve partner account (portal-scoped JWT) |
| `GET`/`POST`/`DELETE /developer/keys[/{id}]` · `/{id}/webhook` | developer session | mint / revoke own keys, set callbacks |
| `POST`/`GET`/`DELETE /admin/api-keys` | admin (`X-Admin-Key`) | issue / list / revoke partner keys |

### Partner API (programmatic access)

External businesses integrate over a key-authenticated surface (`Authorization:
Bearer sk_live_…`) instead of the mobile phone-OTP + JWT flow. Each key maps to a
partner service-account `User`, so partner deliveries reuse the whole delivery
aggregate and stay owner-scoped by `sender_id`. Delivery status changes are pushed
back to the partner as HMAC-signed **outbound webhooks** (emitted from
`DeliveryService._transition` via a Celery task, so a partner's downtime is retried).

Partners onboard themselves: `app/modules/developers/` is an email+password
account that owns keys, minting them through the same `ApiKeyService` the admin
endpoints use. One account owns exactly one service-account `User` shared by all
its keys, so rotating a key preserves the account's delivery history. Portal
sessions and app sessions share a signing secret but are separated by the JWT's
`scope` claim (`developer` vs `user`), so neither reaches the other's endpoints.
Passwords are PBKDF2-SHA256, hashed off the event loop via `anyio.to_thread`.

Modules: `app/modules/api_keys/`, `app/modules/developers/`. Full reference:
[`backend/docs/PARTNER_API.md`](backend/docs/PARTNER_API.md), rendered publicly
at `/developers` on the web site (`web/app/developers/`).
