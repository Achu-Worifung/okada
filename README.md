# OkadaDrop — Peer-to-Peer Package Delivery (Ghana)

> ## ⚠️ This README describes the pre-pivot product
>
> This branch has pivoted from a consumer okada marketplace to **Fleet OS** —
> multi-tenant B2B software that licensed Ghanaian delivery fleets run on. The
> marketplace, the consumer app surface and rider payouts were deleted; `master`
> keeps the full record.
>
> Everything below this banner is **stale** and is kept only until the README is
> rewritten. For the current state, read:
>
> - [`docs/RISK_LEDGER.md`](docs/RISK_LEDGER.md) — what the pivot removed, how
>   each exposure was closed in code, and which ones did not yield
> - [`docs/GO_LIVE.md`](docs/GO_LIVE.md) — what is left before the first paying
>   tenant: entity posture, tax registration, accounts, domains, contracts

OkadaDrop lets a **sender** book an okada (motorbike) **rider** to pick up and deliver
a package across the city, with live tracking and Cash / Mobile-Money payment.

This repository implements the design in `Soma Delivery.dc.html` as a full-stack
app:

| Layer    | Stack                                                            |
|----------|-----------------------------------------------------------------|
| Backend  | Python 3.12 · FastAPI (async) · SQLAlchemy 2.0 · Alembic · PostgreSQL |
| Frontend | Flutter · Riverpod · go_router · Dio · WebSockets               |
| Realtime | FastAPI WebSocket channel (live delivery status)                |
| Providers| Twilio Verify (SMS OTP) · Google Maps (Places/Distance) · Paystack |

```
bokada/
├── backend/            FastAPI service (clean, feature-modular architecture)
├── mobile/             Flutter client (feature-first clean architecture)
├── docker-compose.yml  PostgreSQL (+ optional backend) for local dev
└── README.md
```

## What's implemented (this iteration)

- **Onboarding:** role pick → phone → OTP → JWT session.
- **Sender flow (end-to-end):** home/map → set route → package details →
  schedule → fare quote → confirm & pay → **live tracking** (finding rider →
  on the way → in transit → delivered).
- **Rider flow:** backend endpoints + a stubbed app shell (screens 13–16) for a
  follow-up iteration.

---

## Architecture

**Backend** — strict layering per feature module (`app/modules/<feature>/`):
`router` (validation/HTTP) → `service` (business logic) → `repository` (data
access) → `models` (ORM). Services depend on **interfaces** (`SmsVerifier`,
`GeoProvider`, `PaystackProvider`) injected via FastAPI `Depends`, so providers swap
by config and are faked in tests. Errors flow through one envelope
(`{error: {code, message, details}}`); config is environment-only via
pydantic-settings; logging is structured (structlog).

**Frontend** — feature-first clean architecture
(`lib/features/<feature>/{data,domain,presentation}`). The UI depends only on
domain abstractions through Riverpod providers; one Dio client (with a JWT
interceptor), one WS client, and a shared widget + theme library keep things DRY.
Design tokens (colours, Hanken Grotesk type ramp, radii, the green button shadow)
live in `lib/core/theme`.

---

## Providers (real vs. dev)

You chose **real providers**. They are fully implemented (Twilio Verify, Google
Maps Places/Distance Matrix, Paystack Transactions) and are used when
`PROVIDERS_LIVE=true` and the relevant keys are set in `backend/.env`.

For zero-config local development, `PROVIDERS_LIVE=false` swaps in built-in
**fakes** so the app runs with **no external keys**:

- OTP: any number is verified by the dev code **`000000`**.
- Places: a small set of real Accra locations; distance via haversine.
- Paystack: settles instantly.

To go live, set in `backend/.env`:

```env
PROVIDERS_LIVE=true
TWILIO_ACCOUNT_SID=...      TWILIO_AUTH_TOKEN=...    TWILIO_VERIFY_SERVICE_SID=...
TWILIO_FROM_NUMBER=...      # Programmable SMS sender (delivery OTP to recipients)
TWILIO_PROXY_SERVICE_SID=...  # Twilio Proxy service — in-trip masked calling
GOOGLE_MAPS_API_KEY=...     # Places + Distance Matrix (+ Maps SDK for the app)
PAYSTACK_SECRET_KEY=...     # Paystack Transactions (test or live secret key)
```

### Platform settings live in the database, not in `.env`

The operational knobs — pricing, dispatch tuning, location-search scope, the
rider shift cap, the delivery distance limit, rider verification and the launch
hourly-pay incentive — are stored server-side and edited from the **admin
console → Settings**. A change is live platform-wide on the next request, with
no redeploy, and every change is written to a log in the same panel.

The matching environment variables are **seeds**: each is read once, when the
app first creates the settings row on an empty database, and ignored from then
on. Editing `.env` afterwards changes nothing.

Two deliberate exceptions stay in the environment, because a stored value would
be a control that lies: `WEBHOOK_MAX_RETRIES` (Celery binds it when the worker
starts) and the OTP/partner/developer rate limits (the limiter is intentionally
database-free so it stays cheap in front of the auth path). Secrets, connection
strings, `JWT_SECRET` and `ADMIN_API_KEY` stay in the environment too — the key
that gates the console must not be editable from it.

> **Location search** is worldwide by default, so the app can be booked and used
> from anywhere. Set the country to `gh` under Settings → Location search to
> confine autocomplete to Ghana for launch, and optionally set a search bias
> (Accra is `5.6037`/`-0.1870`) to rank nearby results higher without excluding
> the rest. Real geocoding needs no account — turning on "Use a real geocoder"
> switches search to the free Photon + OSRM stack while OTP and payments stay
> fake.

> **In-trip calling** is masked: rider ↔ sender and rider ↔ recipient reach each
> other through a temporary Twilio Proxy number for the life of the trip, so no
> real number is ever exposed; the session is torn down when the trip completes.
> Without `TWILIO_PROXY_SERVICE_SID` the app falls back to a fake provider (no
> real calls), like every other provider under `PROVIDERS_LIVE=false`.

> The Flutter map view is a styled backdrop (matching the design's illustrated
> map); real geocoding/distance come from Google via the backend. Drop
> `google_maps_flutter` into `lib/shared/widgets/map_backdrop.dart` to make it
> interactive.

---

## Running the backend

### 1. Database

Run from the **repo root** (this uses the root `docker-compose.yml`, whose
Postgres service is named `db`):

```bash
docker compose up -d db        # PostgreSQL on :5432
```

> **Note:** there is a second compose file, `backend/docker-compose.yml`, that
> stands up the *full* dispatch pipeline (postgres, redis, api, worker, beat,
> flower). In that file the Postgres service is named `postgres`, not `db`. To
> run the whole stack in Docker (API included, migrations applied on boot):
>
> ```bash
> cd backend && docker compose up        # needs backend/.env present
> ```
>
> If you go that route, skip steps 2–3 below — the `api` service already serves
> the backend on :8000.

### 2. Install & migrate

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate          # Windows  (source .venv/bin/activate on *nix)
pip install -e ".[dev]"
cp .env.example .env            # then edit if going live
alembic upgrade head
```

### 3. Serve

```bash
uvicorn app.main:app --reload   # http://localhost:8000  ·  docs at /docs

uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload #testing with android
```

### No Postgres handy?

The schema is portable; for a quick spin you can use SQLite:

```bash
# Windows PowerShell
$env:DATABASE_URL="sqlite+aiosqlite:///./soma_dev.db"
alembic upgrade head
uvicorn app.main:app --reload
```

---

## Running the Flutter app

```bash
cd mobile
flutter pub get
flutter run -d chrome \
  --dart-define=API_BASE_URL=http://localhost:8000/api/v1 \
  --dart-define=WS_BASE_URL=ws://localhost:8000/api/v1
```

Log in with any Ghana number; enter OTP **`000000`** (dev mode). Walk the sender
flow through to live tracking. On the tracking screen, use **“Advance status
(demo)”** to drive the lifecycle while the rider app is stubbed — each step is
pushed back over the WebSocket.

> For real Google Maps in the Flutter app, also add your Maps JS key to
> `mobile/web/index.html` and pass `--dart-define=GOOGLE_MAPS_API_KEY=...`.

---

## Running the web site

The marketing site, the Partner API documentation and the developer dashboard
(`web/`) are one Next.js app. Only the dashboard talks to the backend; every
other route prerenders to static HTML.

```bash
cd web
npm install
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000/api/v1 npm run dev  # :3000
```

- `/` — the landing page.
- `/developers` — Partner API docs (overview, auth, reference, webhooks, errors).
- `/developers/dashboard` — sign up, mint and revoke keys, point webhooks, see
  what the account has booked.

`NEXT_PUBLIC_API_BASE_URL` is the same REST base the Flutter app takes as
`API_BASE_URL`, so one running backend serves all three clients.

---

## Verification

**Backend tests** (no DB/network/keys required — SQLite + fakes):

```bash
cd backend && pytest          # unit (pricing) + integration (auth, deliveries, places, tracking)
```

**Live end-to-end smoke test** (start the server first):

```bash
python scripts/smoke_test.py  # OTP → priced delivery → WS replay + 4 live transitions → delivered
```

This was run during development and passes: a delivery is created and priced
(~GH₵30 over 9.46 km), the tracking WebSocket replays history, and each
`pending → accepted → picked_up → in_transit → delivered` transition is pushed
live; the delivery ends `delivered` / `paid`.

---

## API (selected, all under `/api/v1`)

| Method | Path                          | Purpose                          |
|--------|-------------------------------|----------------------------------|
| POST   | `/auth/otp/request`           | Send an SMS code                 |
| POST   | `/auth/otp/verify`            | Verify code → JWT + user         |
| GET    | `/users/me`                   | Current profile                  |
| GET/POST | `/users/me/onboarding`      | Walkthrough state / mark one seen |
| GET    | `/regions`                    | Active service areas (with rider caps) |
| POST   | `/riders/region`              | Rider picks a region (enforces the cap) |
| POST   | `/riders/shifts/clock-in` · `clock-out` | Launch hourly-pay shifts |
| GET    | `/places/autocomplete?q=`     | Place search                     |
| GET    | `/places/resolve?place_id=`   | Resolve a place to coordinates   |
| POST   | `/pricing/quote`              | Fare for a distance              |
| POST   | `/deliveries`                 | Book a delivery (priced server-side) |
| GET    | `/deliveries` · `/{id}`       | List / fetch deliveries          |
| POST   | `/deliveries/{id}/status`     | Advance lifecycle                |
| WS     | `/track/{id}?token=`          | Live status/location stream      |
| POST   | `/admin/notifications`        | Broadcast a push/inbox announcement |
| GET/POST | `/admin/regions`            | Manage service areas + rider caps |
| GET/PATCH | `/admin/settings`          | Launch hourly-pay switch (on/off + rate) |
| POST   | `/developer/register` · `/login` | Self-serve partner account    |
| GET    | `/developer/keys` · `POST`    | List / mint API keys             |
| POST   | `/partner/deliveries`         | Book a delivery with an API key   |
| GET    | `/partner/deliveries/{id}`    | Partner delivery status          |

The partner surface is documented in full in
[`backend/docs/PARTNER_API.md`](backend/docs/PARTNER_API.md) and rendered for
the public at `/developers` on the web site.
```
