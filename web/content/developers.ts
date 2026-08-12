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
/**
 * The Integration guide is written and lives at app/developers/integration/,
 * but is deliberately absent here while it is held back: docsNav drives the
 * sidebar, the "next" pager and the sitemap, so leaving it out is what takes it
 * out of circulation. Put the entry back between Overview and Authentication to
 * publish it — the page itself needs no changes.
 */
export const docsNav = [
  { label: "Overview", href: "/developers", blurb: "What the API does and a five-minute quickstart." },
  { label: "Authentication", href: "/developers/authentication", blurb: "API keys, rotation and rate limits." },
  { label: "Paying for deliveries", href: "/developers/payments", blurb: "Prepaid by Mobile Money, and the account we debit." },
  { label: "API reference", href: "/developers/api-reference", blurb: "Every endpoint, with request and response bodies." },
  { label: "Webhooks", href: "/developers/webhooks", blurb: "Status callbacks and signature verification." },
  { label: "Tracking", href: "/developers/tracking", blurb: "Status only, or the rider's live position on your own map." },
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
    lead: "From nothing to a rider on the way — and a customer watching them — in six steps.",
    steps: [
      {
        title: "Create an account",
        body: "Sign up on the dashboard with an email, a password and your business name, then open the link we send you. Confirming the address is the only thing between signing up and a key — no sales call, no waiting on an operator.",
        href: "/developers/dashboard",
        hrefLabel: "Open the dashboard",
      },
      {
        title: "Mint a key",
        body: "Give it a label you'll recognise later — `Production`, `Staging`. The secret is shown once, at that moment, and never again. Put it in your server's environment, not in your repository.",
      },
      {
        title: "Register the account we debit",
        body: "Deliveries are prepaid by Mobile Money — riders carry no cash, so there is nothing to collect at the door. Register the MoMo account your fares should come off before you book anything: until you do, every booking is refused, because a server has no checkout page to complete.",
        href: "/developers/payments",
        hrefLabel: "Paying for deliveries",
      },
      {
        title: "Quote, then book",
        body: "Price a route with `POST /partner/quotes` if you want to show a fare before committing. Then `POST /partner/deliveries` to book it. The response comes back `pending` while a rider is found — keep its `id` against your own order.",
      },
      {
        title: "Listen for the outcome",
        body: "Point a webhook at your server and you'll be told when the delivery is accepted, picked up, in transit, delivered or cancelled — with the full delivery record in the payload.",
      },
      {
        title: "Show your customer where it is",
        body: "The webhook above is enough for a progress line. If you want the rider moving on a map instead, one open endpoint returns the route and their live position — no key, callable straight from the browser.",
        href: "/developers/tracking",
        hrefLabel: "Tracking a delivery",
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
    { part: "sk_live_", meaning: "Prefix. Always this — there is no test key today, so treat every key as one that dispatches real riders and moves real money." },
    { part: "a1b2c3…", meaning: "256 bits of randomness. The first 14 characters are the key_prefix shown in the dashboard, so you can tell keys apart without exposing the secret." },
  ],
} as const;

/* ====================================================== integration guide = */

/**
 * The chapter the other pages assume.
 *
 * Every other page documents one surface of ours. This one documents the thing
 * the reader actually has to build: two systems, theirs and ours, kept in step
 * with each other. It is deliberately early in the reading order — the endpoint
 * list makes far more sense once you know what holds the two sides together.
 */
export const integration = {
  title: "Integration guide",
  intro:
    "A working integration is four moving parts: an account you can bill, a booking call, a row in your database, and an endpoint we can call back. Here is how they fit.",
  lifecycle: [
    {
      title: "Get coordinates, not addresses",
      body: "We price and navigate on latitude and longitude; the address strings are labels the rider reads. If your own records hold text addresses, turn them into coordinates first — `GET /places/autocomplete?q=` searches Ghanaian addresses, and `GET /places/resolve?place_id=` returns the point for one. Both are open endpoints, so no key is needed to call them.",
    },
    {
      title: "Quote, if you need to show a price",
      body: "`POST /partner/quotes` prices a route without committing to anything. Skip it when you are absorbing the fare yourself — booking prices the delivery regardless, and the quote is not a lock on the price.",
    },
    {
      title: "Book, and keep the id",
      body: "`POST /partner/deliveries` returns a delivery with an `id`. That id is the only thing tying our record to yours: store it on the order row it belongs to, in the same transaction that marks the order dispatched. Everything afterwards — every webhook, every status lookup — arrives keyed by it and nothing else.",
    },
    {
      title: "Receive the callbacks",
      body: "We POST each status change to your endpoint. Look the `delivery_id` up in your own table, move your order along, and answer 2xx quickly. An event for an id you don't recognise is not an error to shout about — log it and return 200, or we will retry it five times.",
    },
    {
      title: "Reconcile what you missed",
      body: "Webhooks are delivered on a best-effort basis: your endpoint goes down, a deploy drops a request, and that status change is gone once the retries are exhausted. A job that sweeps your non-terminal deliveries against `GET /partner/deliveries/{id}` a few times an hour closes that hole. The event trail on that response is the source of truth.",
    },
  ],
  mapping: {
    heading: "The one row that joins us",
    body: "Keep a nullable delivery id and a status on your own order, and you can answer every question that matters — which orders are out, which are stuck, which never got a rider — without a single API call. Everything else is derived.",
  },
  pitfalls: [
    {
      heading: "Events can arrive twice, and out of order",
      body: "A retry can land after the next status has already been delivered. Treat `delivery_id` + `status` as the deduplication key, and never move an order backwards: if you are holding `delivered` and a `picked_up` arrives, drop it.",
    },
    {
      heading: "Booking is not idempotent",
      body: "There is no idempotency key today. If a booking request times out you cannot know whether it landed — list your recent deliveries and look for it before you retry, or you will put two riders on one parcel.",
    },
    {
      heading: "`pending` is not a failure",
      body: "A delivery comes back `pending` and stays there while a rider is found. That is normal for a few seconds at rush hour. Don't poll it in a tight loop and don't treat it as an error — wait for `accepted`, or for `expired` if nobody took it.",
    },
    {
      heading: "The recipient's phone number is load-bearing",
      body: "It is how the rider reaches someone when the address turns out to be a locked gate, and how OTP handover codes are delivered. A wrong number is the most common reason a delivery stalls at the door.",
    },
  ],
  testing: {
    heading: "Testing before you go live",
    body: "There is no sandbox and no test key yet: a booking on a live key dispatches a real rider in Accra and, on Mobile Money, moves real money. Build against these instead, and keep the first real booking for a parcel you actually want moved.",
    tactics: [
      {
        title: "Exercise your webhook handler yourself",
        body: "You hold the signing secret, so you can sign a payload with it and POST it at your own endpoint. That tests the part most likely to be wrong — verification, parsing, your own order lookup — without booking anything.",
      },
      {
        title: "Your first real booking costs a real fare",
        body: "Every booking is prepaid, so there is no free way to exercise the live pipeline — the shortest route in Accra is the cheapest test you can run. Book one, watch it through, and treat the fare as the price of knowing your integration works.",
      },
      {
        title: "Point the webhook at a tunnel while developing",
        body: "The callback URL has to be reachable from the internet, so localhost will not do. A tunnel to your development machine works and is worth setting up on day one — it is the difference between debugging your handler and guessing at it.",
      },
      {
        title: "Book somewhere you can watch",
        body: "For the first live booking, use a pickup and drop-off you can physically see. Every wrong assumption about coordinates shows up as a rider standing in the wrong place.",
      },
    ],
  },
} as const;

/* ================================================================ payments = */

export const payments = {
  title: "Paying for deliveries",
  intro:
    "Every delivery is prepaid by Mobile Money: we debit an account you have registered, at the moment you book. Riders never handle money, so there is nothing to collect at the door, nothing invoiced and nothing settled later.",
  /**
   * One method, deliberately. Riders carry no cash — see the same promise in
   * the app's own help — so billing is a prerequisite for booking at all, not a
   * choice made per delivery. The docs say so once, loudly, rather than leaving
   * a reader to discover it from their first 400.
   */
  prepaid: {
    heading: "There is one way to pay",
    body: "OkadaDrop is prepaid. A delivery is charged to a Mobile Money account you registered, through Paystack, as it is booked — the recipient is never asked for anything and the rider never carries a shilling. There is no cash on delivery, no invoicing and no account terms.",
    consequence: "This makes billing a prerequisite rather than a preference: until an account is registered, every booking you make is refused. Register one before you write the booking call, not after it starts failing.",
  },
  /**
   * The part that catches people out, so it is stated rather than implied: the
   * app can leave the account unset because a human finishes a checkout on
   * their phone. Nobody is holding a phone on a server-to-server booking.
   */
  registration: {
    heading: "Register the account we debit",
    body: "A booking has to name an account to take the money from. Register one first — from the dashboard or with a POST — and every booking after that debits it without naming anything. There is no hosted checkout on the Partner API: there is no one on your side of the request to complete it.",
    steps: [
      "Register a MoMo account on your partner account. The first one you add becomes the default.",
      "Book with `payment_method: \"paystack\"` and no `payment_method_id`. The default is debited.",
      "Or name a specific account with `payment_method_id` when you keep more than one — a separate account per storefront, say.",
    ],
  },
  fields: [
    { name: "provider", type: "mtn | vodafone | airteltigo", note: "The network the number belongs to. Registration fails if the number is not on it." },
    { name: "phone", type: "string", note: "The MoMo number to debit, in Ghana format." },
    { name: "account_name", type: "string", note: "The name on the account. Replaced by the name the network holds when it has one, since that is the copy a debit is checked against." },
    { name: "is_default", type: "boolean", note: "Debit this one when a booking names none. The first account you register becomes the default regardless." },
  ],
  verification: {
    heading: "Accounts are checked before they are saved",
    body: "Registering an account resolves it with the network first. A number that does not exist, or belongs to a different network than the one you named, is refused with a 400 right there — rather than being accepted and failing at your first booking, when a rider is already on the way to a pickup. If the account resolves under a different holder's name, that name is what gets stored: it is the copy the debit is checked against, and a mismatch is the usual reason one is declined.",
    caveat: "If the check itself cannot be completed — the payment provider being unreachable — the account is saved unverified rather than refused. An outage on our side should not stop you setting billing up. It does mean a saved account is not an absolute guarantee of a working one.",
  },
  statuses: [
    { status: "pending", meaning: "The debit has been requested and Paystack has not confirmed it yet. Normal for a few seconds after booking." },
    { status: "paid", meaning: "The money is in — usually within seconds of booking." },
    { status: "failed", meaning: "The debit was declined: an empty wallet, a wrong number, a network outage. The delivery is still booked and a rider may already be riding to it." },
  ],
  rules: [
    {
      heading: "Booking is not blocked on payment",
      body: "A delivery dispatches as soon as it is booked, in parallel with the debit. That keeps riders moving, but it means a `failed` payment can belong to a delivery already on its way — and since the rider collects nothing at the door, a failed debit is money you will have to chase yourself. Watch `payment_status` on the webhook payload rather than assuming a booked delivery is a paid one.",
    },
    {
      heading: "Removing an account is not a refund",
      body: "Deleting a registered account stops future bookings debiting it. Deliveries already booked against it are untouched, and money already taken stays taken.",
    },
    {
      heading: "Cancelling does not refund you",
      body: `A delivery is debited when it is booked, not when a rider accepts, so by the time you cancel the money has usually already moved. Cancellation stops the delivery; it does not return the fare, and there is no refund endpoint. Mail ${developers.supportEmail} to have one returned.`,
    },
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
    "Ten keyed endpoints cover the whole lifecycle, plus one open read for tracking. Bodies are JSON in and JSON out, times are ISO-8601 in UTC, money is in Ghana cedis and every id is a UUID.",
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
      path: "/partner/payment-methods",
      summary: "List the Mobile Money accounts you can be debited from.",
      detail: "Default first. Never returns anything provider-internal.",
    },
    {
      method: "POST",
      path: "/partner/payment-methods",
      summary: "Register a Mobile Money account to pay for deliveries.",
      detail: "The first account you register becomes the default automatically.",
    },
    {
      method: "DELETE",
      path: "/partner/payment-methods/{id}",
      summary: "Remove a Mobile Money account.",
      detail:
        "Stops future bookings debiting it. Deliveries already booked against it, and money already taken, are unaffected.",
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
    {
      method: "GET",
      path: "/track/{id}/public",
      summary: "Redacted progress, route and the rider's live position. No key.",
      detail:
        "Outside /partner deliberately: the delivery id is the credential, so this is the one endpoint you can call from your customer's browser. See Tracking.",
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
    { name: "payment_method", type: "paystack", required: true, note: "The only value. Deliveries are prepaid by Mobile Money — riders carry no cash. See Paying for deliveries." },
    { name: "payment_method_id", type: "UUID", required: false, note: "Which registered MoMo account to debit. Omit and your default is used." },
    { name: "package_description", type: "string", required: false, note: "A note for the rider — 'fragile', 'ask for Ama at reception'." },
    { name: "verification_method", type: "none | otp | photo", required: false, note: "Proof of handover. `otp` texts the recipient a code the rider must enter; `photo` requires an uploaded picture." },
    { name: "scheduled_at", type: "ISO-8601", required: false, note: "Book ahead. Omit to dispatch now." },
    { name: "additional_stops", type: "array", required: false, note: "Up to 10 earlier drop-offs, visited in the order given before the address above. One rider carries the lot." },
  ],
  /** Fields of one entry in `additional_stops` — a drop in its own right. */
  stopFields: [
    { name: "dropoff_address", type: "string", required: true, note: "Human-readable, shown to the rider." },
    { name: "dropoff_lat / dropoff_lng", type: "number", required: true, note: "Where this stop is." },
    { name: "recipient_name", type: "string", required: true, note: "Who takes the parcel at this stop." },
    { name: "recipient_phone", type: "string", required: true, note: "Ghana format. Each stop is called on its own number." },
    { name: "package_size", type: "small | medium | large", required: true, note: "What this stop's parcel is." },
    { name: "package_description", type: "string", required: false, note: "A note for the rider about this stop." },
  ],
  /**
   * Open endpoints, outside /partner and needing no key. Documented here because
   * booking demands coordinates and telling someone to "geocode it first"
   * without saying what with is not advice.
   */
  geocoding: {
    heading: "Turning an address into coordinates",
    body: "Booking takes latitude and longitude, so text addresses have to be resolved first. Two open endpoints do it — no API key, and they are the same ones the OkadaDrop app searches with, so they know Ghanaian addresses that a general geocoder does not.",
    endpoints: [
      {
        method: "GET",
        path: "/places/autocomplete?q=",
        summary: "Search addresses, returning suggestions with a place_id each.",
      },
      {
        method: "GET",
        path: "/places/resolve?place_id=",
        summary: "Turn one suggestion into the coordinates you book with.",
      },
    ] satisfies Endpoint[],
    note: "Resolve once, when the customer picks the address — not on every booking. A stored coordinate is faster, cheaper and cannot drift on you between the order and the dispatch.",
  },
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

/* ================================================================ tracking = */

export const tracking = {
  title: "Tracking a delivery",
  intro:
    "Two ways to show a customer where their parcel is: the status it has reached, or the rider moving on a map. Pick one per product — the first is a webhook you already receive, the second is one open endpoint you poll.",
  modes: [
    {
      name: "Status only",
      tagline: "No map, no coordinates, no polling loop.",
      body: "You already have this: every status change arrives at your webhook, and GET /partner/deliveries/{id} answers the same question on demand. Render the five states as a progress line and you have told the customer everything that matters about where their parcel is — accepted, picked up, in transit, delivered. Most integrations should stop here. It costs nothing to run and there is nothing to keep in sync.",
      best: "Order pages, confirmation emails, anything that is read once or twice.",
    },
    {
      name: "The rider's live position",
      tagline: "Coordinates you can plot on your own map.",
      body: "GET /track/{delivery_id}/public returns the route, the per-drop ETAs and, while the trip is in flight, the rider's current latitude and longitude. It needs no API key — the delivery id is the credential — so you can call it straight from the customer's browser and draw the dot with whatever map library you already use.",
      best: "A live tracking page a customer sits and watches while they wait.",
    },
  ],
  hosted: {
    heading: "Or send them to ours",
    body: "Every delivery has a page on this site already, with the same map: link your customer to /track?id={delivery_id} and there is nothing to build, host or keep working. Worth taking seriously before you write a tracking page of your own — it is the only option here with no code in it.",
  },
  payloadFields: [
    { name: "reference", type: "string", note: "The short human reference — SOMA-8F3B2C1E. What a customer quotes at you on the phone." },
    { name: "status", type: "string", note: "The same seven values the webhook sends." },
    { name: "pickup_lat / pickup_lng", type: "number", note: "Where the parcel was collected. Always present." },
    { name: "dropoff_lat / dropoff_lng", type: "number", note: "The final destination. Always present." },
    { name: "eta_min", type: "number | null", note: "Minutes to the final drop, traffic-aware. Null when the trip is not live." },
    { name: "rider.name / vehicle / rating", type: "string | null", note: "Enough to recognise the person at the door: a first name and an initial, the bike, a rating." },
    { name: "rider.lat / rider.lng", type: "number | null", note: "The live position. Null until a rider is on the job, and again after the drop — see below." },
    { name: "stops[]", type: "array", note: "Each earlier drop on a multi-drop trip, with its own coordinates, status and cumulative eta_min." },
    { name: "events[]", type: "array", note: "The timeline: every status change with a timestamp, and the coordinate it happened at." },
  ],
  rules: [
    {
      heading: "The rider's position is optional, always",
      body: "rider.lat and rider.lng are null before a rider accepts, after the parcel is delivered, and any time that rider's app stops reporting — a dead battery, a tunnel, a phone in a pocket with no signal. We would rather show you nothing than a dot parked where the rider was ten minutes ago. Draw the route first and treat the dot as something that may or may not be there; a map that throws when the field is null will break on a perfectly normal delivery.",
    },
    {
      heading: "Poll every 5–10 seconds, and stop",
      body: "There is no push channel on this endpoint. Poll while the delivery is live and stop the moment it reads delivered, cancelled or expired — a tab left open on a finished delivery is the most common way to burn a rate limit. Faster than five seconds buys you nothing either: the ETA is recomputed at most every 20 seconds behind the endpoint.",
    },
    {
      heading: "The id is the credential",
      body: "No key, no signature — anyone holding the delivery id can read this. That is what makes it safe to put in your customer's browser, and it is why the response is redacted: no phone numbers, no fare, no handover code, and names cut to a first name and an initial. Treat a delivery id like an unlisted link. If you need the full record, call /partner/deliveries/{id} from your server with your key.",
    },
    {
      heading: "Call it from the browser if you like",
      body: "The endpoint answers cross-origin requests from any site, so a tracking page can fetch it directly with no proxy of your own in the middle. Doing it server-side works exactly the same way — it is the same URL either way.",
    },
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
    "If your systems cannot accept an inbound request — no public endpoint, or a network that will not allow one — the REST API is enough on its own. Poll GET /partner/deliveries/{id} for the deliveries you have open. It costs you a request per delivery per check instead of a callback per change, so keep it to deliveries that are not yet in a terminal state.",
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
