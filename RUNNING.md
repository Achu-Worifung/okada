# Running Soma locally

Two pieces run together: the **backend** (FastAPI on your PC) and the **Flutter
app** (Chrome on the PC, or a physical Android phone). Pick the phone or the web
path below — the backend steps are the same for both.

> **Dev mode:** with `PROVIDERS_LIVE=false` (the default in `.env`), no external
> keys are needed. Log in with **any** Ghana number and OTP code **`000000`**.

---

## 1. Backend

### 1a. Database

From the **repo root** (root `docker-compose.yml`, service name `db`):

```bash
docker compose up -d db          # PostgreSQL on :5432
```

No Docker? Use SQLite instead — see [README.md](README.md#no-postgres-handy).

### 1b. Install, configure, migrate (first time only)

```bash
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1        # PowerShell  (source .venv/bin/activate on *nix)
pip install -e ".[dev]"
cp .env.example .env              # leave PROVIDERS_LIVE=false for dev
alembic upgrade head
```

### 1c. Serve

Bind to **all interfaces** so a phone on the LAN can reach it (not just
`localhost`):

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Check it: open <http://localhost:8000/health> → `{"status":"ok"}`.
API docs at <http://localhost:8000/docs>.

---

## 2a. Run on a physical Android phone

The phone reaches the backend over Wi-Fi by the **PC's LAN IP** — on the phone,
`localhost` means the phone itself.

**Requirements**
- Phone and PC on the **same Wi-Fi**, with no "client/AP isolation" on the router.
- Backend started with `--host 0.0.0.0` (step 1c).
- Debug builds already allow plain-HTTP traffic (set in
  `mobile/android/app/src/debug/AndroidManifest.xml`).

**One-time: open the firewall port** (PowerShell **as Administrator**):

```powershell
New-NetFirewallRule -DisplayName "Soma dev API 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
```

**Find your PC's Wi-Fi IP** (look for the `192.168.x.x` under your Wi-Fi adapter):

```powershell
ipconfig
```

The app's default base URL is baked to **`192.168.0.166`** (see
`mobile/lib/core/config/app_config.dart`). If your IP matches, just run:

```bash
cd mobile
flutter pub get
flutter run                       # with the phone connected & USB debugging on
```

If your IP is different (DHCP can change it), either update the default in
`app_config.dart`, or override per-run:

```bash
flutter run \
  --dart-define=API_BASE_URL=http://<PC-IP>:8000/api/v1 \
  --dart-define=WS_BASE_URL=ws://<PC-IP>:8000/api/v1
```

**Sanity check from the phone:** open `http://<PC-IP>:8000/health` in the phone's
browser. `{"status":"ok"}` = networking is good; a timeout = firewall or Wi-Fi
isolation, not the app.

---

## 2b. Run on Chrome / desktop (PC)

Here `localhost` is correct, so override the LAN-IP default:

```bash
cd mobile
flutter pub get
flutter run -d chrome \
  --dart-define=API_BASE_URL=http://localhost:8000/api/v1 \
  --dart-define=WS_BASE_URL=ws://localhost:8000/api/v1
```

CORS for the random Chrome dev-server port is handled in `backend/app/main.py`
(any localhost port is reflected in non-production environments).

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| "Something went wrong. Please try again." on the phone number screen | App can't reach the backend | Confirm `/health` works from the same device; check IP, firewall, Wi-Fi |
| Works on Chrome, fails on phone | `localhost` / wrong IP, or firewall | Use the PC's LAN IP; open port 8000; same Wi-Fi |
| Phone `/health` times out | Firewall or router client-isolation | Add the firewall rule; disable AP isolation |
| Was working, now broken | PC's DHCP IP changed | Re-run `ipconfig`, update the IP |
| OTP code rejected | Not in dev mode | Ensure `PROVIDERS_LIVE=false` in `backend/.env`; code is `000000` |
| `405 Method Not Allowed` on a route you know exists (e.g. `POST /deliveries/order`) | Running a **stale Docker image** — the API code is baked in at build time (no live reload), so merged/pulled changes aren't in the container | Rebuild: `docker compose up -d --build` (see [Docker](#full-stack-in-docker-optional)) |

---

## Full stack in Docker (optional)

To run postgres + redis + api + celery worker/beat + flower together:

```bash
cd backend && docker compose up   # needs backend/.env present
```

This serves the API on :8000 itself (migrations run on boot), so skip steps
1b–1c above. Note: in `backend/docker-compose.yml` the Postgres service is named
`postgres` (not `db`).

> **Rebuild after code changes.** The `api`, `worker`, `beat` and `flower`
> services use `build: .` with **no source bind-mount and no `--reload`** — the
> code is copied into the image when it's built. So pulling/merging new backend
> code does **not** update a running stack; you must rebuild the image:
>
> ```bash
> cd backend && docker compose up -d --build
> ```
>
> On boot the `api` service runs `alembic upgrade head` automatically, so any new
> migrations apply against the persisted `pgdata` volume (no data loss, and
> idempotent). If a rebuild seems to be skipped from layer cache, force it:
>
> ```bash
> docker compose build --no-cache api worker beat && docker compose up -d
> ```
>
> Symptom of a stale image: a `405 Method Not Allowed` on a route you know
> exists (the request falls through to a different route that doesn't allow that
> method).

---

## Tests & smoke test

```bash
cd backend && pytest                # unit + integration, no DB/keys needed

python scripts/smoke_test.py        # live end-to-end (start the server first)
```
