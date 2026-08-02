/**
 * Every word of the developer documentation lives here.
 *
 * Same rule as content/site.ts: copy in this file, layout in the components.
 * The pages under app/developers/ read these exports, so adding an endpoint or
 * a webhook event is an edit here, not a JSX change.
 *
 * This documents the Partner API — see backend/docs/PARTNER_API.md, which this
 * is the public rendering of. Keep the two in step.
 */

import { site } from "@/content/site";

export const developers = {
  /** The base every path below is relative to. Points at the real host in prod. */
  apiBase: "https://api.okadadrop.com/api/v1",
  supportEmail: `developers@${site.url.replace("https://", "")}`,
  /** Per-key request budget, mirroring PARTNER_RATE_LIMIT in the backend. */
  rateLimit: "120 requests per minute",
} as const;

/**
 * The docs sidebar. Order here is the order a first-time reader should follow,
 * and it lists reading only — every entry is a document that renders in
 * DocsShell and drives the "next" pager at the foot of each page.
 */
export const docsNav = [
  { label: "Overview", href: "/developers", blurb: "What the API does and a five-minute quickstart." },
  { label: "Authentication", href: "/developers/authentication", blurb: "API keys, rotation and rate limits." },
  { label: "API reference", href: "/developers/api-reference", blurb: "Every endpoint, with request and response bodies." },
  { label: "Webhooks", href: "/developers/webhooks", blurb: "Status callbacks and signature verification." },
  { label: "Errors", href: "/developers/errors", blurb: "The error envelope and what each code means." },
] as const;

/**
 * The dashboard, kept out of docsNav on purpose.
 *
 * It is a signed-in tool, not a chapter: it has no place in a reading order and
 * shouldn't be the terminus of one. The rail still links to it — someone
 * halfway through Authentication needs a key right then — but as a way out of
 * the docs rather than the next thing to read.
 */
export const docsConsole = {
  label: "Dashboard",
  href: "/developers/dashboard",
  blurb: "Create an account and manage your keys.",
} as const;

/* ============================================================== overview === */

export const overview = {
  title: "OkadaDrop for developers",
  intro:
    "Book and track okada deliveries from your own systems. One POST puts a parcel on a verified rider in Accra; a webhook tells you the moment it lands.",
  useCases: [
    {
      title: "Online shops",
      body: "Turn a paid order into a dispatched rider without anyone opening an app. Send the tracking state straight to your customer.",
    },
    {
      title: "Pharmacies and labs",
      body: "Same-hour delivery of prescriptions and samples, with a proof-of-delivery record attached to every job.",
    },
    {
      title: "Restaurants and kitchens",
      body: "Push each order to a rider as it leaves the pass, and get a delivered callback for your own reconciliation.",
    },
    {
      title: "Internal tooling",
      body: "Documents between branches, spare parts between depots — booked from the systems your staff already use.",
    },
  ],
  principles: [
    {
      title: "The same pipeline as the app",
      body: "A partner delivery is dispatched, priced, tracked and paid for by exactly the code that serves the OkadaDrop app. There is no second-class queue: your parcel and a walk-up sender's compete for the same riders on the same terms.",
    },
    {
      title: "Server to server",
      body: "Keys authenticate a business, not a person. There is no phone-OTP step, no session to keep alive, and nothing to embed in a browser or a mobile binary.",
    },
    {
      title: "Push, don't poll",
      body: "Every status change is POSTed to your endpoint, signed, and retried with backoff if you are down. Polling works too — it is just slower and noisier.",
    },
  ],
  quickstart: {
    heading: "Quickstart",
    lead: "From nothing to a rider on the way, in four steps.",
    steps: [
      {
        title: "Create an account",
        body: "Sign up on the dashboard with an email, a password and your business name. No sales call, no waiting on an operator to mint you a key.",
        href: "/developers/dashboard",
        hrefLabel: "Open the dashboard",
      },
      {
        title: "Mint a key",
        body: "Give it a label you'll recognise later — `Production`, `Staging`. The secret is shown once, at that moment, and never again. Put it in your server's environment, not in your repository.",
      },
      {
        title: "Quote, then book",
        body: "Price a route with `POST /partner/quotes` if you want to show a fare before committing. Then `POST /partner/deliveries` to book it. The response comes back `pending` while a rider is found.",
      },
      {
        title: "Listen for the outcome",
        body: "Point a webhook at your server and you'll be told when the delivery is accepted, picked up, in transit, delivered or cancelled — with the full delivery record in the payload.",
      },
    ],
  },
} as const;

/* ======================================================== authentication === */

export const authentication = {
  title: "Authentication",
  intro:
    "Every request to the Partner API carries an API key as a bearer token. A key identifies a business, never a person, and is only ever seen by your server.",
  sections: [
    {
      heading: "Sending your key",
      body: "Put the raw key in the Authorization header on every request. There is no login step and no token to refresh.",
    },
    {
      heading: "What a key can reach",
      body: "A key resolves to your partner account. Deliveries you book belong to it and nobody else can read them — and every key on your account shares that identity, so a delivery booked with an old key is still visible after you rotate to a new one.",
    },
    {
      heading: "Storing it",
      body: "The secret is returned exactly once, in the response that creates it. OkadaDrop stores only a SHA-256 hash, so we cannot show it to you again and a stolen copy of our database yields nothing usable. If you lose it, revoke the key and mint another.",
    },
    {
      heading: "Rotating",
      body: "Mint the replacement first, deploy it, then revoke the old key. Both work at once for as long as you need, and revocation takes effect on the next request. In-flight deliveries booked with the revoked key carry on untouched.",
    },
  ],
  rateLimit: {
    heading: "Rate limits",
    body: `Requests are counted per key: ${developers.rateLimit}. Over the line you get a 429 with a Retry-After header telling you how many seconds until the window resets. Back off for that long rather than retrying immediately.`,
  },
  keyAnatomy: [
    { part: "sk_live_", meaning: "Prefix. Always this — there is no separate test key today." },
    { part: "a1b2c3…", meaning: "256 bits of randomness. The first 14 characters are the key_prefix shown in the dashboard, so you can tell keys apart without exposing the secret." },
  ],
} as const;

/* ========================================================== api reference == */

export type Endpoint = {
  method: "GET" | "POST" | "PUT" | "DELETE";
  path: string;
  summary: string;
  detail?: string;
};

export const reference = {
  title: "API reference",
  intro:
    "Six endpoints cover the whole lifecycle. Bodies are JSON in and JSON out, times are ISO-8601 in UTC, money is in Ghana cedis and every id is a UUID.",
  endpoints: [
    {
      method: "POST",
      path: "/partner/quotes",
      summary: "Price a pickup → drop-off pair.",
      detail:
        "Costs nothing and commits to nothing. Uses the same rate card as the app: a base fare, a distance fee over the real road distance, and a flat service fee.",
    },
    {
      method: "POST",
      path: "/partner/deliveries",
      summary: "Book a delivery.",
      detail:
        "Priced and dispatched server-side. Returns immediately with status `pending`; a rider is found within seconds and you are told about it by webhook.",
    },
    {
      method: "GET",
      path: "/partner/deliveries",
      summary: "List your deliveries, newest first.",
      detail: "Paginated with `limit` (default 20, max 100) and `offset`.",
    },
    {
      method: "GET",
      path: "/partner/deliveries/{id}",
      summary: "Fetch one delivery.",
      detail: "Includes the full event trail — every status change with its timestamp.",
    },
    {
      method: "POST",
      path: "/partner/deliveries/{id}/cancel",
      summary: "Cancel a delivery.",
      detail:
        "Allowed until the rider has picked the parcel up. Free before a rider accepts.",
    },
    {
      method: "GET",
      path: "/partner/webhook",
      summary: "Read your configured callback URL.",
    },
    {
      method: "PUT",
      path: "/partner/webhook",
      summary: "Set, replace or clear your callback URL.",
      detail:
        "Setting a URL returns a fresh signing secret and invalidates the previous one. Send `null` to stop receiving callbacks.",
    },
  ] satisfies Endpoint[],
  bookingFields: [
    { name: "pickup_address", type: "string", required: true, note: "Human-readable, shown to the rider." },
    { name: "pickup_lat / pickup_lng", type: "number", required: true, note: "Where the rider collects. Accuracy here is what makes a pickup quick." },
    { name: "dropoff_address", type: "string", required: true, note: "Human-readable, shown to the rider." },
    { name: "dropoff_lat / dropoff_lng", type: "number", required: true, note: "Where it is going." },
    { name: "package_size", type: "small | medium | large", required: true, note: "What a bike can carry: an envelope, a backpack, a boot-sized box." },
    { name: "recipient_name", type: "string", required: true, note: "Who the rider is handing it to." },
    { name: "recipient_phone", type: "string", required: true, note: "Ghana format, e.g. +233209876543. Used for masked calling, never shared in the clear." },
    { name: "payment_method", type: "cash | paystack", required: true, note: "Cash to the rider, or Mobile Money through Paystack." },
    { name: "package_description", type: "string", required: false, note: "A note for the rider — 'fragile', 'ask for Ama at reception'." },
    { name: "verification_method", type: "none | otp | photo", required: false, note: "Proof of handover. `otp` texts the recipient a code the rider must enter; `photo` requires an uploaded picture." },
    { name: "scheduled_at", type: "ISO-8601", required: false, note: "Book ahead. Omit to dispatch now." },
  ],
  statuses: [
    { status: "pending", meaning: "Booked. Looking for a rider." },
    { status: "accepted", meaning: "A rider took the job and is riding to your pickup." },
    { status: "picked_up", meaning: "The parcel is on the bike." },
    { status: "in_transit", meaning: "On the way to the drop-off." },
    { status: "delivered", meaning: "Handed over. Terminal." },
    { status: "cancelled", meaning: "Called off by you or by the sender. Terminal." },
    { status: "expired", meaning: "No rider could be found before the deadline. Terminal — book again." },
  ],
} as const;

/* ================================================================ webhooks = */

export const webhooks = {
  title: "Webhooks",
  intro:
    "Point OkadaDrop at an HTTPS endpoint on your server and every status change arrives there within a second of happening — signed, so you can prove it came from us.",
  events: [
    { event: "delivery.accepted", when: "A rider took the job. The payload names them." },
    { event: "delivery.picked_up", when: "The parcel is on the bike." },
    { event: "delivery.in_transit", when: "The rider is heading to the drop-off." },
    { event: "delivery.delivered", when: "Handed over. The one most integrations act on." },
    { event: "delivery.cancelled", when: "The delivery was called off." },
    { event: "delivery.expired", when: "No rider was found in time." },
  ],
  rules: [
    {
      heading: "Answer fast",
      body: "Return any 2xx as soon as you have the payload safely queued. Do your own work afterwards — a slow endpoint is treated as a failed one after 10 seconds.",
    },
    {
      heading: "Expect retries",
      body: "A non-2xx or a timeout is retried with exponential backoff, up to five times. Your handler must be idempotent: the same event can legitimately arrive twice.",
    },
    {
      heading: "Verify every request",
      body: "Check the X-Soma-Signature header before you trust a single field. An unsigned or wrongly-signed request is not from OkadaDrop, whatever it claims in the body.",
    },
    {
      heading: "Rotating the secret",
      body: "Setting a new webhook URL issues a new signing secret and retires the old one immediately. Deploy the new secret before you change the URL.",
    },
  ],
  fallback:
    "Webhooks need the full pipeline (Redis and a Celery worker) running behind the API. Without it the REST API still works — poll GET /partner/deliveries/{id} for status instead.",
} as const;

/* ================================================================== errors = */

export const errors = {
  title: "Errors",
  intro:
    "Every error, from any endpoint, uses one envelope. Read the HTTP status for what to do and the code for why it happened.",
  codes: [
    { status: "400", code: "bad_request", meaning: "The request was understood but is not valid — a cancel on an already-delivered parcel, for instance." },
    { status: "401", code: "unauthorized", meaning: "Missing, malformed or revoked API key. Not retryable: fix the key." },
    { status: "404", code: "not_found", meaning: "No such delivery on your account. A delivery belonging to another partner reads as missing, not forbidden." },
    { status: "409", code: "conflict", meaning: "The action collides with the delivery's current state." },
    { status: "422", code: "validation_error", meaning: "A field is missing or the wrong type. `details.errors` names each one." },
    { status: "429", code: "rate_limited", meaning: "Rate limit exceeded. Wait the number of seconds in Retry-After, then retry." },
    { status: "500", code: "internal_error", meaning: "Our fault. Retry with backoff, and tell us if it persists." },
    { status: "502", code: "provider_error", meaning: "A downstream provider (maps, SMS, payments) failed. Safe to retry with backoff." },
  ],
  retryAdvice:
    "Retry 429, 502 and 500 with exponential backoff and a jitter. Never retry a 4xx other than 429 — the request will fail identically every time.",
} as const;
