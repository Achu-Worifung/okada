import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, RefTable } from "@/components/docs/primitives";
import { developers, webhooks } from "@/content/developers";

export const metadata: Metadata = {
  title: "Webhooks",
  description:
    "Receive signed delivery status callbacks from OkadaDrop, verify the HMAC signature, and handle retries idempotently.",
  alternates: { canonical: "/developers/webhooks" },
};

const SET_URL = `curl -X PUT ${developers.apiBase}/partner/webhook \\
  -H "Authorization: Bearer $SOMA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"webhook_url": "https://acme.example/hooks/okadadrop"}'

# The response carries the signing secret. This is the only time you see it.
{
  "webhook_url": "https://acme.example/hooks/okadadrop",
  "webhook_secret": "9f2a...c41e"
}`;

const PAYLOAD = `POST https://acme.example/hooks/okadadrop
X-Soma-Signature: sha256=4c1f9b...
Content-Type: application/json

{
  "event": "delivery.delivered",
  "delivery_id": "8f3b2c1e-...",
  "status": "delivered",
  "occurred_at": "2026-07-30T12:34:56+00:00",
  "data": {
    "id": "8f3b2c1e-...",
    "status": "delivered",
    "total_fare": 26.36,
    "recipient_name": "Ama"
  }
}`;

const VERIFY_PY = `import hashlib
import hmac

def verify(raw_body: bytes, header: str, secret: str) -> bool:
    """Compare over the RAW bytes — re-serialising the JSON changes them."""
    expected = "sha256=" + hmac.new(
        secret.encode(), raw_body, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, header)`;

const VERIFY_JS = `import { createHmac, timingSafeEqual } from "node:crypto";

export function verify(rawBody, header, secret) {
  const expected =
    "sha256=" + createHmac("sha256", secret).update(rawBody).digest("hex");
  const a = Buffer.from(expected);
  const b = Buffer.from(header ?? "");
  return a.length === b.length && timingSafeEqual(a, b);
}`;

const HANDLER = `# Answer first, work afterwards. A handler that does its
# processing before responding will be retried while it is still busy.
@app.post("/hooks/okadadrop")
async def okadadrop_webhook(request):
    raw = await request.body()
    if not verify(raw, request.headers.get("X-Soma-Signature"), SECRET):
        return Response(status_code=401)

    event = json.loads(raw)
    # Idempotent: the same delivery_id + status may arrive more than once.
    await queue.enqueue(event)
    return Response(status_code=200)`;

export default function WebhooksPage() {
  return (
    <DocsShell
      current="/developers/webhooks"
      title={webhooks.title}
      intro={webhooks.intro}
    >
      <h2>Pointing OkadaDrop at your endpoint</h2>
      <p>
        Set the URL once, either from the dashboard or from the API. Setting it
        returns a signing secret — capture it from that response, because it is
        never shown again.
      </p>
      <CodeBlock code={SET_URL} lang="bash" title="curl" />

      <h2>Events</h2>
      <p>
        One event per status change, for deliveries booked on your account only.
      </p>
      <RefTable
        caption="Webhook events and when each fires"
        columns={[
          { key: "event", header: "Event", mono: true },
          { key: "when", header: "Fires when" },
        ]}
        rows={webhooks.events.map((row) => ({ event: row.event, when: row.when }))}
      />

      <h2>What arrives</h2>
      <p>
        The envelope names the event and the delivery; <code>data</code> is the
        same full delivery object the REST API returns, so a webhook is usually
        enough on its own — you rarely need to call back for more.
      </p>
      <CodeBlock code={PAYLOAD} lang="json" title="Callback" />

      <h2>Verifying the signature</h2>
      <p>
        Every request carries <code>X-Soma-Signature</code>: an HMAC-SHA256 of
        the raw request body, keyed with your webhook secret. Recompute it over
        the exact bytes you received — not over a re-serialised object, whose
        key order and whitespace will differ — and compare in constant time.
      </p>
      <CodeBlock code={VERIFY_PY} lang="python" title="Python" />
      <CodeBlock code={VERIFY_JS} lang="javascript" title="Node" />

      <Callout tone="warn" title="Verify before you parse">
        An endpoint that acts on the body before checking the signature is an
        endpoint anyone on the internet can drive. Check first, then parse.
      </Callout>

      <h2>Handling them well</h2>
      {webhooks.rules.map((rule) => (
        <div key={rule.heading}>
          <h3>{rule.heading}</h3>
          <p>{rule.body}</p>
        </div>
      ))}
      <CodeBlock code={HANDLER} lang="python" title="A sound handler" />

      <h2>If you can&rsquo;t receive callbacks</h2>
      <p>{webhooks.fallback}</p>
    </DocsShell>
  );
}
