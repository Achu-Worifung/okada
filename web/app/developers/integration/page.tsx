import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout } from "@/components/docs/primitives";
import { integration } from "@/content/developers";

/**
 * Held back for now: the page builds and is reachable by URL, but is out of
 * `docsNav`, so nothing links to it, the pager skips it and it is absent from
 * the sitemap. `noindex` finishes the job — an unlinked page is still
 * indexable if anyone shares the URL. Drop the `robots` line and restore the
 * docsNav entry to publish it.
 */
export const metadata: Metadata = {
  title: "Integration guide",
  description:
    "How an OkadaDrop integration fits together end to end: geocode, book, store the delivery id against your order, handle callbacks, and reconcile what you miss.",
  alternates: { canonical: "/developers/integration" },
  robots: { index: false, follow: false },
};

const SCHEMA = `ALTER TABLE orders
  ADD COLUMN okada_delivery_id  uuid UNIQUE,
  ADD COLUMN okada_status       text;

CREATE INDEX orders_okada_open_idx ON orders (okada_status)
  WHERE okada_status NOT IN ('delivered', 'cancelled', 'expired');`;

const BOOK_AND_STORE = `# Book, then record the id in the same transaction that marks the
# order dispatched. If the booking succeeds and this write does not,
# you have a rider carrying a parcel you can no longer account for.
delivery = book_delivery(order)

with db.transaction():
    order.okada_delivery_id = delivery["id"]
    order.okada_status = delivery["status"]   # "pending"
    order.dispatched_at = now()`;

const HANDLER = `@app.post("/hooks/okadadrop")
async def okadadrop_webhook(request):
    raw = await request.body()
    if not verify(raw, request.headers.get("X-Soma-Signature"), SECRET):
        return Response(status_code=401)

    event = json.loads(raw)
    order = await orders.find_by_delivery_id(event["delivery_id"])
    if order is None:
        # Not ours, or a delivery booked before this table existed. A 200
        # retires the event; anything else earns five retries for nothing.
        log.info("unknown delivery %s", event["delivery_id"])
        return Response(status_code=200)

    # Forward-only. A retried "picked_up" can land after "delivered", and
    # walking the order backwards would un-complete something finished.
    if RANK[event["status"]] > RANK[order.okada_status]:
        await orders.set_status(order.id, event["status"])

    return Response(status_code=200)`;

const RECONCILE = `# Every few minutes: ask about the deliveries you believe are still
# open. This is what closes the gap when a callback never lands —
# a deploy, a blip, five retries exhausted against a dead endpoint.
for order in orders.where_okada_status_open():
    delivery = get_delivery(order.okada_delivery_id)
    if delivery["status"] != order.okada_status:
        await orders.set_status(order.id, delivery["status"])`;

const SIGN_TEST = `# Test your handler without booking anything: you hold the secret,
# so you can produce a signature we would have produced.
import hashlib, hmac, json, requests

payload = json.dumps({
    "event": "delivery.delivered",
    "delivery_id": "8f3b2c1e-...",   # an id your test order carries
    "status": "delivered",
    "occurred_at": "2026-08-01T12:34:56+00:00",
    "data": {"id": "8f3b2c1e-...", "status": "delivered"},
}).encode()

signature = "sha256=" + hmac.new(
    WEBHOOK_SECRET.encode(), payload, hashlib.sha256
).hexdigest()

requests.post(
    "http://localhost:8000/hooks/okadadrop",
    data=payload,
    headers={
        "X-Soma-Signature": signature,
        "Content-Type": "application/json",
    },
)`;

export default function IntegrationPage() {
  return (
    <DocsShell
      current="/developers/integration"
      title={integration.title}
      intro={integration.intro}
    >
      <h2>The shape of it</h2>
      <ol className="not-prose">
        {integration.lifecycle.map((step, i) => (
          <li
            key={step.title}
            className="flex gap-4 border-b border-divider py-5 last:border-0"
          >
            <span
              aria-hidden="true"
              className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-full bg-tint text-small font-extrabold text-tint-ink"
            >
              {i + 1}
            </span>
            <div className="min-w-0">
              <h3 className="text-body font-extrabold tracking-[-0.01em] text-ink">
                {step.title}
              </h3>
              <p className="mt-1.5 text-small leading-[1.65] text-secondary">
                {step.body}
              </p>
            </div>
          </li>
        ))}
      </ol>

      <h2>{integration.mapping.heading}</h2>
      <p>{integration.mapping.body}</p>
      <p>
        Two columns on the order you already have is the entire data model. The
        delivery id is the join; the status is a cache of ours, so your own
        screens render without an API call, and the partial index is what makes
        the reconciliation sweep further down cheap.
      </p>
      <CodeBlock code={SCHEMA} lang="sql" title="Your side" />

      <Callout title="The id is the whole contract">
        Every callback we send and every lookup you make is keyed by the
        delivery id and nothing else. We do not know your order numbers, and we
        will never send you one — so if that id is not written down against the
        order, an arriving webhook has nowhere to go.
      </Callout>

      <h2>Booking</h2>
      <p>
        Book, then store. The order in which those two happen is the difference
        between an integration that reconciles and one that leaks deliveries
        nobody can account for.
      </p>
      <CodeBlock code={BOOK_AND_STORE} lang="python" title="Book and record" />

      <h2>Handling callbacks</h2>
      <p>
        Verify, look up, move forward, answer. Everything slow — sending the
        customer an email, reprinting a label — belongs after the response, not
        before it.
      </p>
      <CodeBlock code={HANDLER} lang="python" title="A handler that holds up" />

      <h2>Reconciling</h2>
      <p>
        Callbacks are the fast path, not the guaranteed one. A sweep over your
        open deliveries is what turns "we usually know" into "we always know",
        and it is a dozen lines.
      </p>
      <CodeBlock code={RECONCILE} lang="python" title="A reconciliation sweep" />

      <h2>What catches people out</h2>
      {integration.pitfalls.map((pitfall) => (
        <div key={pitfall.heading}>
          <h3>{pitfall.heading}</h3>
          <p>{pitfall.body}</p>
        </div>
      ))}

      <h2>{integration.testing.heading}</h2>
      <p>{integration.testing.body}</p>

      <Callout tone="warn" title="Every key is a live key">
        There is no sandbox and no test mode. A booking made while you are still
        wiring things up dispatches a real rider to a real address, and a Mobile
        Money booking debits your account for it. Cancel before a rider accepts
        if you book one by accident.
      </Callout>

      <div className="not-prose mt-6 grid gap-3 sm:grid-cols-2">
        {integration.testing.tactics.map((tactic) => (
          <div key={tactic.title} className="rounded-card border border-border p-5">
            <h3 className="text-body font-extrabold tracking-[-0.01em] text-ink">
              {tactic.title}
            </h3>
            <p className="mt-2 text-small leading-[1.6] text-secondary">
              {tactic.body}
            </p>
          </div>
        ))}
      </div>

      <h3>Driving your own handler</h3>
      <p>
        The signing secret is yours, so you can produce a signature identical to
        ours and POST it at your endpoint. This exercises verification, parsing
        and your order lookup — the three places integrations actually break —
        with nothing booked and nobody dispatched.
      </p>
      <CodeBlock code={SIGN_TEST} lang="python" title="A signed test event" />
    </DocsShell>
  );
}
