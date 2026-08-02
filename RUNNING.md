# Running OkadaDrop — riders & test scenarios

OkadaDrop is a two-sided marketplace: **senders** book packages and **riders** accept
and deliver them, matched by the **dispatch** pipeline. This guide is about
standing up a dispatch-capable backend, **creating riders**, and **running test
cases using them** — from a one-command simulator to hand-driven API calls.

> **Dev mode:** with `PROVIDERS_LIVE=false` (the default in `.env`) no external
> keys are needed. Log in with **any** Ghana number and OTP code **`000000`**;
> the first login for a phone auto-creates a **sender**, which you then promote
> to a rider.

---

## 1. Bring up a dispatch-capable stack

**Riders only receive jobs when dispatch is running.** Dispatch needs Redis +
Celery. Without `REDIS_URL` + a running Redis + a Celery **worker** + Celery
**beat**, the app binds `NullDispatcher`: deliveries are created (API returns
201) but **no rider is ever offered a job**. The Docker stack wires all of this
for you:

```bash
cd backend
docker compose up -d --build      # postgres, redis, api, worker, beat, flower
```

- Serves the API on `:8000` (migrations run on boot).
- Flower (Celery monitoring) is on <http://localhost:5555>.
- Health check: <http://localhost:8000/health> → `{"status":"ok"}`.

> **Rebuild after code changes.** `api`, `worker`, `beat` and `flower` use
> `build: .` with **no source bind-mount and no `--reload`** — code is baked into
> the image at build time. Pulling/merging new backend code does **not** update a
> running stack; you must rebuild: `docker compose up -d --build`. On boot the
> `api` service runs `alembic upgrade head` automatically. If a rebuild seems
> skipped from layer cache, force it:
> `docker compose build --no-cache api worker beat && docker compose up -d`.
>
> Symptom of a stale image: `405 Method Not Allowed` on a route you know exists.

Running without Docker? You still need all four for dispatch: `REDIS_URL` set,
Redis up, `celery -A app.core.celery_app:celery_app worker`, and
`celery -A app.core.celery_app:celery_app beat`. The plain
`uvicorn app.main:app` path (see [§4](#4-drive-it-by-hand-in-the-app)) is fine
for UI work but **won't dispatch** to riders.

---

## 2. Create riders

### Option A — the simulator (recommended)

The simulator spins up N riders and M senders that drive the **real** HTTP +
WebSocket wire protocol: riders go online, heartbeat GPS, listen for offers, and
walk real Accra street routes; senders book packages and watch them on the
tracking socket. This is the fastest way to get live riders on the map.

Run every command **from the repo root** (`D:\okada`), not from inside
`simulator/` — the package is imported as `simulator.run`, so a bare
`python -m run` fails with `ModuleNotFoundError: No module named 'simulator'`.

```bash
# from the repo root
python -m venv simulator/.venv
simulator/.venv/Scripts/python -m pip install -r simulator/requirements.txt   # POSIX: .venv/bin/python

simulator/.venv/Scripts/python -m simulator.run --drivers 5 --customers 2      # POSIX: .venv/bin/python
```

(If you've **activated** the venv you can just call `python -m simulator.run …`,
but still from the repo root.)

`run.py` preflights that dispatch is actually available and **exits 2 with
instructions** if it isn't — so bring up the stack in [§1](#1-bring-up-a-dispatch-capable-stack)
first. Rider phones are derived from the agent index (`+2332410000NN`), so reruns
reuse the same rider accounts instead of filling the DB with strangers.

**Disable OTP rate limits for simulation.** Every agent logs in via OTP, and the
production defaults cap that at **5 requests / 10 min per IP** — a multi-agent run
trips `ApiError: HTTP 429 Too many requests`. For local runs set both limiters to
`0` in `backend/.env`, then **restart the API** so the new settings load:

```ini
OTP_REQUEST_LIMIT=0
OTP_VERIFY_LIMIT=0
```

See `simulator/README.md` for the full design notes (presence TTL, OSRM routing,
the invariants it checks).

### Option B — one rider by hand (API)

Useful when you want a single controllable rider. Every account starts as a
sender; promoting to `rider`, getting **verified**, and going online (run in
Git Bash; `jq` optional):

```bash
BASE=http://localhost:8000/api/v1
PHONE=+233241000099

# 1. Log in — any Ghana number, dev OTP 000000. First login auto-creates a sender.
curl -s -X POST $BASE/auth/otp/request  -H 'Content-Type: application/json' -d "{\"phone\":\"$PHONE\"}"
TOKEN=$(curl -s -X POST $BASE/auth/otp/verify -H 'Content-Type: application/json' \
  -d "{\"phone\":\"$PHONE\",\"code\":\"000000\"}" | jq -r .access_token)

# 2. Become a rider.
curl -s -X PATCH $BASE/users/me -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"role":"rider"}'

# 2b. Submit the required documents. A rider can't go online until verified.
# In dev (PROVIDERS_LIVE=false) each upload AUTO-APPROVES, so this is all it
# takes. Point -F at any small image; the four types are fixed.
for doc in ghana_card license insurance selfie; do
  curl -s -X PUT $BASE/riders/verification/documents/$doc \
    -H "Authorization: Bearer $TOKEN" \
    -F "file=@./doc.jpg;type=image/jpeg" >/dev/null
done
# Check: GET $BASE/riders/verification → {"status":"approved", ...}

# 3. Go online inside Accra so nearby bookings can reach you.
curl -s -X POST $BASE/riders/online -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"is_online":true,"current_lat":5.5560,"current_lng":-0.1820}'

# 4. Heartbeat every <15s to stay in the dispatch index (presence TTL is 15s).
curl -s -X POST $BASE/riders/location -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d '{"lat":5.5560,"lng":-0.1820}'
```

> **Verification gate.** `POST /riders/online` returns `403` with
> `details.reason = "verification_required"` until the rider's four documents
> (`ghana_card`, `license`, `insurance`, `selfie`) are all approved. Dev mode
> auto-approves on upload; in production an admin approves via
> `POST /admin/verification/documents/{id}/review` (guarded by the `X-Admin-Key`
> header — set `ADMIN_API_KEY` to enable it). The simulator uploads these for
> every rider automatically, so scripted runs need no extra steps.
>
> **Skipping it while testing.** Set `REQUIRE_RIDER_VERIFICATION=false` in
> `backend/.env` (then restart the API) and step 2b becomes unnecessary: every
> rider reads as `approved` with no documents at all, and `/riders/online`
> stops checking. It is separate from `PROVIDERS_LIVE`, so you can keep real
> maps and payments while skipping document review. `ENVIRONMENT=production`
> ignores the flag and always enforces the gate.

Offers then arrive over `WS /ws/rider?token=$TOKEN` (receive-only). Accept with
`POST /riders/offers/{delivery_id}/accept`, then advance the job with
`POST /riders/deliveries/{delivery_id}/status` (`picked_up` → `in_transit` →
`delivered`). If you stop heartbeating for 15s the rider ages out of the GEO
index and stops getting offers — which is exactly why the simulator exists.

### Option C — in the mobile app

Log in as usual, then **Account → switch to Rider** (this `PATCH`es your role and
drops you on the rider home at `/rider`). The first time, the availability card
shows **Get verified** instead of **Go online** — tap it to upload the four
documents (camera or gallery). In dev these auto-approve, so you can go online
right after; the backend enforces the same gate for real in production. Handy for
eyeballing the rider UI; use A or B when you need many riders or scripted control.

---

## 3. Run test cases using riders

### Simulator scenarios

Each flag steers riders down a specific dispatch path. Exit code is `0` when
every invariant held, `1` on a violation, `2` on preflight failure.

| Command | What it exercises |
|---|---|
| `--drivers 1 --customers 1 --offline` | Smallest happy path, no OSRM. Start here. |
| `--drivers 5 --customers 2` | Default load shape, real routes. |
| `--accept-delay 16` | Rider accepts a **lapsed** offer → `accept` must return `409`. |
| `--decline-prob 1.0` | Every rider declines → re-dispatch → widen → `expired`. |
| `--bbox wide` | Pickups beyond the 8 km ceiling → nothing matches, on purpose. |
| `--clustered` | All riders on one point → fastest way to race for one offer. |
| `--offline` | Straight lines instead of OSRM. Deterministic; isolates sim bugs. |

The hard invariant: **no delivery is ever accepted by two riders**. A non-empty
`INVARIANT VIOLATIONS` block in the summary fails the run.

### Backend tests (no stack needed)

Unit + integration tests run with an in-memory setup — no DB, Redis or keys:

```bash
cd backend && pytest
```

### End-to-end smoke test (stack up)

Drives the full sender journey + live WebSocket tracking against a running API:

```bash
cd backend && python scripts/smoke_test.py
```

---

## 4. Drive it by hand in the app

For manual sender/rider testing in the Flutter UI (Chrome or a physical phone).

### Chrome / desktop

`localhost` is correct here, so override the LAN-IP default:

```bash
cd mobile
flutter pub get
flutter run -d chrome \
  --dart-define=API_BASE_URL=http://localhost:8000/api/v1 \
  --dart-define=WS_BASE_URL=ws://localhost:8000/api/v1
```

### Physical Android phone

The phone reaches the backend over Wi-Fi by the **PC's LAN IP** (`localhost` on
the phone is the phone itself). Both devices must share Wi-Fi with no client/AP
isolation, and the backend must be reachable on the LAN.

1. **Open the firewall port** (PowerShell **as Administrator**, one time):
   ```powershell
   New-NetFirewallRule -DisplayName "OkadaDrop dev API 8000" -Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow
   ```
2. **Find your PC's Wi-Fi IP** (`192.168.x.x`): `ipconfig`.
3. The app's default base URL is baked to **`192.168.0.166`** (see
   `mobile/lib/core/config/app_config.dart`). If your IP matches, just
   `flutter run`; otherwise override per run:
   ```bash
   flutter run \
     --dart-define=API_BASE_URL=http://<PC-IP>:8000/api/v1 \
     --dart-define=WS_BASE_URL=ws://<PC-IP>:8000/api/v1
   ```

**Sanity check from the phone:** open `http://<PC-IP>:8000/health`.
`{"status":"ok"}` = networking is good; a timeout = firewall or Wi-Fi isolation.

---

## Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Deliveries book but **no rider is ever offered** the job | Dispatch is off (`NullDispatcher`) — no Redis / worker / beat | Use the Docker stack ([§1](#1-bring-up-a-dispatch-capable-stack)); confirm `worker` and `beat` are up |
| `ModuleNotFoundError: No module named 'simulator'` | Ran from inside `simulator/` (e.g. `python -m run`) | Run from the repo root: `python -m simulator.run …` |
| `python -m simulator.run` exits with code **2** | Preflight: dispatch not available | Bring up Redis + Celery worker + beat, then rerun |
| `ApiError: HTTP 429 Too many requests` during login | OTP rate limiter (5 req / 10 min / IP) vs many agents | Set `OTP_REQUEST_LIMIT=0` and `OTP_VERIFY_LIMIT=0` in `backend/.env`, restart the API |
| A rider stops receiving offers after ~15s | Heartbeat lapsed → aged out of the GEO index (presence TTL 15s) | Keep `POST /riders/location` firing under 15s apart (the simulator does this automatically) |
| `403 verification_required` on `POST /riders/online` | Rider isn't verified (documents not all approved) | Upload the four docs ([§2 Option B](#option-b--one-rider-by-hand-api)); dev auto-approves. Or skip the gate entirely for testing with `REQUIRE_RIDER_VERIFICATION=false`. Confirm with `GET /riders/verification` |
| Documents stay `pending` after upload | `PROVIDERS_LIVE=true` → uploads wait for a real admin review | Review them via `POST /admin/verification/documents/{id}/review` (needs `ADMIN_API_KEY`), or set `REQUIRE_RIDER_VERIFICATION=false` to bypass verification while testing |
| Rider can't complete an OTP delivery (`422 otp_mismatch`) | The sender chose OTP verification; the rider needs the recipient's code | In dev no SMS is sent — the code is logged by the fake sender (`fake_sms_message` in the API logs) and stored on the delivery row. Enter that 4-digit code. Multi-drop: each waypoint has its own code, checked by `POST …/stops/{stop_id}/delivered` |
| Rider can't complete a photo delivery (`409 proof_required`) | Sender chose photo proof; no photo uploaded yet | Rider uploads via `POST /riders/deliveries/{id}/proof` (the app's "Add proof photo" button) before completing. Multi-drop waypoints upload to `POST …/stops/{stop_id}/proof` |
| `405 Method Not Allowed` on a route that exists | Stale Docker image (code baked in at build time) | `docker compose up -d --build` ([§1](#1-bring-up-a-dispatch-capable-stack)) |
| "Something went wrong. Please try again." on the phone number screen | App can't reach the backend | Confirm `/health` works from the same device; check IP, firewall, Wi-Fi |
| Works on Chrome, fails on phone | `localhost` / wrong IP, or firewall | Use the PC's LAN IP; open port 8000; same Wi-Fi |
| Was working, now broken | PC's DHCP IP changed | Re-run `ipconfig`, update the IP |
| OTP code rejected | Not in dev mode | Ensure `PROVIDERS_LIVE=false` in `backend/.env`; code is `000000` |
