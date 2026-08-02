# OkadaDrop Partner API

The Partner API lets an external business (e.g. an e-commerce shop) **book and
track deliveries programmatically**, server to server, without the mobile app's
phone-OTP login. It authenticates with an **API key** and delivers status updates
via **outbound webhooks**.

All endpoints live under `/api/v1` (same as the rest of the backend).

---

## Authentication

Send your key as a bearer token on every partner request:

```
Authorization: Bearer sk_live_<your-key>
```

A key maps to a partner *service account*; deliveries you book belong to it and are
only visible to you. Keys are **shown once** at issue time — store the secret then.
Requests are rate-limited per key (default 120/min; `429` with `Retry-After` when
exceeded).

### Getting a key (self-serve)

A partner signs up for a **developer account** and mints their own keys — no
operator involved. The web dashboard at `/developers/dashboard` (see `web/`) is a
browser client for these endpoints:

```bash
# Sign up. Returns a portal session token (JWT, scope "developer").
curl -X POST https://<host>/api/v1/developer/register \
  -H "Content-Type: application/json" \
  -d '{"email": "dev@acme.gh", "password": "…", "company": "Acme Shop"}'

# Mint a key with that session. The raw secret is in this response, once.
curl -X POST https://<host>/api/v1/developer/keys \
  -H "Authorization: Bearer <session-token>" \
  -H "Content-Type: application/json" \
  -d '{"label": "Production", "webhook_url": "https://acme.example/hooks/okadadrop"}'
```

- `POST /api/v1/developer/register` · `POST /api/v1/developer/login` — account.
- `GET  /api/v1/developer/me` — the signed-in account.
- `GET  /api/v1/developer/keys` · `POST` — list / mint (secret returned once).
- `DELETE /api/v1/developer/keys/{id}` — revoke immediately.
- `PUT  /api/v1/developer/keys/{id}/webhook` — set/clear a key's callback.
- `GET  /api/v1/developer/deliveries` — everything booked on the account.

Every key on one account shares a single partner service-account `User`, so
rotating a key keeps the account's delivery history visible. Portal sessions and
app (phone-OTP) sessions are separated by the token's `scope` claim: neither can
be used on the other's endpoints.

### Getting a key (admin)

An operator can still mint a key directly, through the admin endpoints guarded by
the shared `X-Admin-Key` secret (`ADMIN_API_KEY` in the backend env). Keys issued
this way have no portal account attached and each gets its own service account:

```bash
curl -X POST https://<host>/api/v1/admin/api-keys \
  -H "X-Admin-Key: $ADMIN_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"label": "Acme Shop", "webhook_url": "https://acme.example/hooks/okadadrop"}'
```

Response (the **only** time `api_key` and `webhook_secret` are returned):

```json
{
  "id": "…", "label": "Acme Shop",
  "api_key": "sk_live_…", "key_prefix": "sk_live_a1b2c3",
  "webhook_url": "https://acme.example/hooks/okadadrop",
  "webhook_secret": "…"
}
```

- `GET  /api/v1/admin/api-keys` — list keys (metadata only, never the secret).
- `DELETE /api/v1/admin/api-keys/{id}` — revoke a key immediately.

---

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/partner/quotes` | Fare quote for a pickup→dropoff coordinate pair. |
| `POST` | `/api/v1/partner/deliveries` | Book a delivery (priced + dispatched server-side). |
| `GET`  | `/api/v1/partner/deliveries` | List your deliveries (paginated: `limit`, `offset`). |
| `GET`  | `/api/v1/partner/deliveries/{id}` | Fetch one delivery (status, events, fare). |
| `POST` | `/api/v1/partner/deliveries/{id}/cancel` | Cancel a delivery (until picked up). |
| `GET`  | `/api/v1/partner/webhook` | Read your configured callback URL. |
| `PUT`  | `/api/v1/partner/webhook` | Set/replace (returns a fresh secret) or clear the callback URL. |

Request/response bodies for booking and quotes are identical to the app's
`DeliveryCreate` / `DeliveryRead` and pricing schemas — see `/docs` (OpenAPI).

### Book a delivery

```bash
curl -X POST https://<host>/api/v1/partner/deliveries \
  -H "Authorization: Bearer sk_live_…" \
  -H "Content-Type: application/json" \
  -d '{
    "pickup_address": "Osu, Accra", "pickup_lat": 5.556, "pickup_lng": -0.182,
    "dropoff_address": "East Legon, Accra", "dropoff_lat": 5.636, "dropoff_lng": -0.153,
    "package_size": "small", "recipient_name": "Ama", "recipient_phone": "+233209876543",
    "payment_method": "cash"
  }'
```

The response is a full delivery (status starts `pending` while a rider is found).

---

## Webhooks

When a partner delivery changes status (`accepted`, `picked_up`, `in_transit`,
`delivered`, `cancelled`, `expired`), OkadaDrop POSTs a JSON event to your `webhook_url`:

```json
{
  "event": "delivery.delivered",
  "delivery_id": "…",
  "status": "delivered",
  "occurred_at": "2026-07-30T12:34:56+00:00",
  "data": { "...": "the same DeliveryRead the REST API returns" }
}
```

### Verifying the signature

Each request carries `X-Soma-Signature: sha256=<hex>` — an HMAC-SHA256 of the raw
body under your `webhook_secret`. Recompute it over the exact bytes received and
compare in constant time:

```python
import hashlib, hmac

def verify(raw_body: bytes, header: str, secret: str) -> bool:
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)
```

Return a `2xx` promptly. Non-2xx (or a timeout) is retried with backoff
(`WEBHOOK_MAX_RETRIES`, default 5). Setting a new webhook URL rotates the secret,
invalidating the old one.

> Webhooks require the full pipeline (Redis + a Celery worker). Without Redis the
> API still works; poll `GET /partner/deliveries/{id}` for status instead.
