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
- `GET  /api/v1/developer/payment-methods` · `POST` · `DELETE /{id}` — the MoMo
  accounts deliveries are debited from (see [Paying for deliveries](#paying-for-deliveries)).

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
| `GET`  | `/api/v1/partner/payment-methods` | List the MoMo accounts this partner is debited from. |
| `POST` | `/api/v1/partner/payment-methods` | Register a MoMo account to pay for deliveries. |
| `DELETE` | `/api/v1/partner/payment-methods/{id}` | Remove one (bookings already made are unaffected). |
| `GET`  | `/api/v1/partner/webhook` | Read your configured callback URL. |
| `PUT`  | `/api/v1/partner/webhook` | Set/replace (returns a fresh secret) or clear the callback URL. |
| `GET`  | `/api/v1/track/{id}/public` | **No key.** Redacted progress, route and the rider's live position — see [Tracking](#tracking). |

Request/response bodies for booking and quotes are identical to the app's
`DeliveryCreate` / `DeliveryRead` and pricing schemas — see `/docs` (OpenAPI).
That includes `additional_stops`: up to 10 earlier drop-offs on one rider,
visited in the order supplied before the delivery's final destination.

Booking takes coordinates, not addresses. The open `/api/v1/places/autocomplete`
and `/api/v1/places/resolve` endpoints (no key) turn a text address into the
point to book with.

### Book a delivery

```bash
curl -X POST https://<host>/api/v1/partner/deliveries \
  -H "Authorization: Bearer sk_live_…" \
  -H "Content-Type: application/json" \
  -d '{
    "pickup_address": "Osu, Accra", "pickup_lat": 5.556, "pickup_lng": -0.182,
    "dropoff_address": "East Legon, Accra", "dropoff_lat": 5.636, "dropoff_lng": -0.153,
    "package_size": "small", "recipient_name": "Ama", "recipient_phone": "+233209876543",
    "payment_method": "paystack"
  }'
```

The response is a full delivery (status starts `pending` while a rider is found).

### Locking a quote (guaranteeing the price you show a customer)

`POST /partner/quotes` returns the fare **plus a signed `quote_token`**:

```json
{
  "base_fare": 10.0, "distance_km": 6.2, "distance_fee": 12.03,
  "service_fee": 2.0, "total_fare": 24.03,
  "quote_id": "…", "quote_token": "eyJ…", "expires_at": "2026-08-06T12:15:00Z"
}
```

Pass that `quote_token` back on `POST /partner/deliveries` and the booking is
charged **exactly** the fare you were quoted — even if the rate card changed in
between. This is what lets you quote a customer a number and have it hold through
checkout: the price is fixed at quote time, not recomputed at booking.

The lock is honoured until `expires_at` (default 15 minutes) and only for the
route it was quoted for. Past the window the quote is simply **re-priced at the
current rate** — an expired quote is not refused, it just no longer holds the old
price (so a booking always succeeds; capture `total_fare` from the response to
see what was actually charged). A **tampered or wrong-route** token, by contrast,
is rejected with `422`. Omit `quote_token` and the delivery is priced at the
current rate card at booking time, as before.

---

## Tracking

Two levels, and a partner picks one per product — not per delivery.

**Status only.** Webhooks (below), or `GET /partner/deliveries/{id}` if the
partner cannot receive inbound requests. Both carry the status and the event
trail; neither carries a coordinate. Enough for an order page that says
"picked up · in transit · delivered", and the cheaper thing to run.

**The rider's live position.** `GET /api/v1/track/{delivery_id}/public` — the
same endpoint the OkadaDrop tracking page polls:

```bash
curl https://<host>/api/v1/track/8f3b2c1e-…/public
```

```json
{
  "reference": "SOMA-8F3B2C1E",
  "status": "in_transit",
  "pickup_lat": 5.556, "pickup_lng": -0.182,
  "dropoff_lat": 5.636, "dropoff_lng": -0.153,
  "eta_min": 12,
  "rider": { "name": "Kwame A.", "vehicle": "Honda CG125", "rating": 4.8,
             "lat": 5.59, "lng": -0.17 },
  "stops": [{ "sequence": 0, "dropoff_lat": 5.59, "dropoff_lng": -0.17, "eta_min": 6, "…": "…" }],
  "events": [{ "status": "accepted", "lat": 5.556, "lng": -0.182, "…": "…" }]
}
```

Properties worth knowing before it is built against:

- **No API key.** The delivery id *is* the credential, which is what lets a
  partner hand the reference to their own customer. It is also why the response
  is redacted: names reduced to a first name and an initial, no phone numbers,
  no fare, no handover code. A partner needing the private record calls
  `/partner/deliveries/{id}` with their key.
- **`rider.lat`/`lng` are null unless the trip is in flight** and that rider's
  app is reporting. Absent before a rider accepts, after the drop, and whenever
  the heartbeat lapses. A map must treat the dot as optional, not as a field
  that will always be there. `PublicTrackingService._live_position` is where
  that rule lives.
- **Readable from any origin.** The route sets `Access-Control-Allow-Origin: *`
  itself, so a partner's browser can poll it directly whatever `CORS_ORIGINS`
  says. See the docstring on `get_public_tracking` for why that is safe here and
  nowhere else.
- **Poll it, don't stream it.** Every 5–10s while the delivery is live; stop at
  `delivered`, `cancelled` or `expired`. The ETA is recomputed at most every 20s
  server-side, so polling faster buys nothing. (The WebSocket at
  `WS /api/v1/track/{id}` is the app's push channel and needs a user JWT — it is
  not part of the partner surface.)

Partners who want neither can send their customer to
`https://okadadrop.com/track?id={delivery_id}`, which is the hosted page and
needs no integration at all.

---

## Paying for deliveries

Deliveries are **prepaid**. Riders carry no money and collect nothing at the
door, so `paystack` is the only bookable method — a Mobile Money account **you
registered** is debited as the delivery is booked.

`payment_method: "cash"` is **refused with a `400`**. `PaymentMethod.CASH` remains
in the enum for rows written before that was settled, not as something bookable.

A booking must also resolve to a saved account: `payment_method_id` if it names
one, otherwise the account's default. **With neither, the booking is refused with
a `400`** — see `_resolve_billing` in `app/modules/api_keys/partner_router.py`.

This is the one place partner behaviour deliberately departs from the app's. A
sender who names no account gets a Paystack *hosted checkout* and finishes it on
their phone; a partner is a server, with nobody to send to a checkout page, so
that transaction would sit unpaid behind a delivery already out with a rider.

```bash
curl -X POST https://<host>/api/v1/partner/payment-methods \
  -H "Authorization: Bearer sk_live_…" \
  -H "Content-Type: application/json" \
  -d '{"provider": "mtn", "phone": "+233241112222", "account_name": "Acme Shop Ltd"}'
```

The first account registered becomes the default whether or not `is_default` says
so — an account holding methods but no default has nothing to fall back on.

**Registration verifies the account** (`_verify` in
`app/modules/payment_methods/service.py`). The number is resolved with the network
through Paystack's account lookup before the row is written:

- Resolved → saved, and the **holder's name from the network replaces**
  `account_name`, since that is the copy a debit is checked against.
- Not resolved (bad number, or the wrong network named) → `400`, nothing saved.
- Lookup **unreachable** → saved unverified, with a `momo_verification_unavailable`
  warning in the log. A Paystack outage must not lock partners out of setting up
  billing, so an indeterminate answer is not treated as a refusal.

The same verification runs on all three registration surfaces — the app's
`/payment-methods`, `/partner/payment-methods` and `/developer/payment-methods` —
because they share `add_for_user`.

The same records are reachable from the portal with a session token
(`GET|POST /api/v1/developer/payment-methods`, `DELETE …/{id}`), because a
developer registering billing may not have minted a key yet. Both surfaces write
to the account's single service-account user, so either one is the same account.

Note that **booking does not block on payment**: the delivery dispatches while the
debit runs, so a `failed` payment can belong to a delivery already moving. There
is no refund endpoint — cancelling stops the delivery, not the charge.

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
>
> This is an operator's note and stays here. The public docs tell partners only
> what they can act on — that polling is the fallback when they cannot receive an
> inbound request. Whose Redis is down is not their problem to reason about.

---

## The public rendering

`web/content/developers.ts` is the partner-facing version of this document, and
the pages under `web/app/developers/` render it. Adding an endpoint or changing a
payment rule means editing both — this file for whoever runs the backend, that
one for whoever integrates against it.
