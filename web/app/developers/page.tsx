import type { Metadata } from "next";
import { CodeTabs } from "@/components/docs/code-tabs";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout } from "@/components/docs/primitives";
import { Icon } from "@/components/icons";
import { developers, overview } from "@/content/developers";

export const metadata: Metadata = {
  title: "Developers",
  description:
    "Book and track okada deliveries across Accra from your own systems. REST API, API keys, signed webhooks — and a dashboard you can sign up for yourself.",
  alternates: { canonical: "/developers" },
};

const QUICKSTART = `# 1. Price the route (optional — booking prices it anyway)
curl -X POST ${developers.apiBase}/partner/quotes \\
  -H "Authorization: Bearer $SOMA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "pickup_lat": 5.5560, "pickup_lng": -0.1820,
    "dropoff_lat": 5.6360, "dropoff_lng": -0.1530
  }'

# 2. Book it
curl -X POST ${developers.apiBase}/partner/deliveries \\
  -H "Authorization: Bearer $SOMA_API_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{
    "pickup_address": "Osu, Accra",
    "pickup_lat": 5.5560, "pickup_lng": -0.1820,
    "dropoff_address": "East Legon, Accra",
    "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
    "package_size": "small",
    "recipient_name": "Ama",
    "recipient_phone": "+233209876543",
    "payment_method": "paystack"
  }'`;

const QUICKSTART_JS = `// 1. Price the route (optional — booking prices it anyway)
const quote = await fetch("${developers.apiBase}/partner/quotes", {
  method: "POST",
  headers: {
    Authorization: \`Bearer \${process.env.SOMA_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    pickup_lat: 5.556, pickup_lng: -0.182,
    dropoff_lat: 5.636, dropoff_lng: -0.153,
  }),
}).then((r) => r.json());

// 2. Book it
const delivery = await fetch("${developers.apiBase}/partner/deliveries", {
  method: "POST",
  headers: {
    Authorization: \`Bearer \${process.env.SOMA_API_KEY}\`,
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    pickup_address: "Osu, Accra",
    pickup_lat: 5.556, pickup_lng: -0.182,
    dropoff_address: "East Legon, Accra",
    dropoff_lat: 5.636, dropoff_lng: -0.153,
    package_size: "small",
    recipient_name: "Ama",
    recipient_phone: "+233209876543",
    payment_method: "paystack",
  }),
}).then((r) => r.json());`;

const QUICKSTART_PY = `import os
import requests

auth = {"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"}

# 1. Price the route (optional — booking prices it anyway)
quote = requests.post(
    "${developers.apiBase}/partner/quotes",
    headers=auth,
    json={
        "pickup_lat": 5.5560, "pickup_lng": -0.1820,
        "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
    },
).json()

# 2. Book it
delivery = requests.post(
    "${developers.apiBase}/partner/deliveries",
    headers=auth,
    json={
        "pickup_address": "Osu, Accra",
        "pickup_lat": 5.5560, "pickup_lng": -0.1820,
        "dropoff_address": "East Legon, Accra",
        "dropoff_lat": 5.6360, "dropoff_lng": -0.1530,
        "package_size": "small",
        "recipient_name": "Ama",
        "recipient_phone": "+233209876543",
        "payment_method": "paystack",
    },
).json()`;

export default function DevelopersPage() {
  return (
    <DocsShell
      current="/developers"
      title={overview.title}
      intro={overview.intro}
    >
      {/* Hero: the value prop, the proof, and the way in — all above the fold.
          A developer scans for the code before the prose, so the whole
          integration sits here rather than two-thirds down the page. */}
      <div className="not-prose">
        <div className="rounded-card border border-tint-border bg-tint p-6 sm:p-7">
          <p className="text-lead font-bold tracking-[-0.01em] text-tint-ink">
            One POST puts a parcel on a verified rider. A webhook tells you the
            moment it lands.
          </p>
          <p className="mt-2 text-small text-tint-ink">
            No SDK and no sales call — an API key and two requests.
          </p>
          <div className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-3">
            <a
              href="/developers/dashboard"
              className="inline-flex h-12 items-center gap-2 rounded-button bg-signal px-6 text-small font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] transition-transform duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.97]"
            >
              Create a developer account
              <Icon name="arrowRight" size={18} strokeWidth={2.2} />
            </a>
            <a
              href="#quickstart"
              className="inline-flex items-center gap-1.5 text-small font-bold text-tint-ink underline decoration-[1.5px] underline-offset-[3px]"
            >
              Read the quickstart
            </a>
          </div>
          <p className="mt-3 text-micro text-tint-ink">
            Free, self-serve. You get a key in about a minute.
          </p>
        </div>

        <p className="mt-6 text-small font-semibold text-secondary">
          The entire integration — price a route, then book it:
        </p>
        <div className="mt-3">
          <CodeTabs
            samples={[
              { label: "curl", lang: "bash", code: QUICKSTART },
              { label: "JavaScript", lang: "javascript", code: QUICKSTART_JS },
              { label: "Python", lang: "python", code: QUICKSTART_PY },
            ]}
          />
        </div>
      </div>

      <Callout title="Everything is server-side">

        A key books deliveries and spends real money. Keep it on your server, out
        of your repository, and never in a browser bundle or a mobile binary —
        anything shipped to a device can be read off it.
      </Callout>

      <h2>What you can build</h2>
      <div className="not-prose grid gap-3 sm:grid-cols-2">
        {overview.useCases.map((useCase) => (
          <div key={useCase.title} className="rounded-card border border-border p-5">
            <h3 className="text-body font-extrabold tracking-[-0.01em] text-ink">
              {useCase.title}
            </h3>
            <p className="mt-2 text-small leading-[1.6] text-secondary">
              {useCase.body}
            </p>
          </div>
        ))}
      </div>

      <h2>How it works</h2>
      <div className="not-prose grid gap-3 sm:grid-cols-3">
        {overview.principles.map((principle) => (
          <div key={principle.title} className="rounded-card border border-border p-5">
            <h3 className="text-body font-extrabold tracking-[-0.01em] text-ink">
              {principle.title}
            </h3>
            <p className="mt-2 text-small leading-[1.6] text-secondary">
              {principle.body}
            </p>
          </div>
        ))}
      </div>

      <h2 id="quickstart">{overview.quickstart.heading}</h2>
      <p>{overview.quickstart.lead}</p>

      <ol className="not-prose">
        {overview.quickstart.steps.map((step, i) => (
          <li key={step.title} className="flex gap-4 border-b border-divider py-5 last:border-0">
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
              {"href" in step && step.href && (
                <a
                  href={step.href}
                  className="mt-2.5 inline-flex items-center gap-1.5 text-small font-bold text-signal hover:text-tint-ink"
                >
                  {step.hrefLabel}
                  <Icon name="arrowRight" size={16} strokeWidth={2.2} />
                </a>
              )}
            </div>
          </li>
        ))}
      </ol>

      <h2>Getting help</h2>
      <p>
        The interactive OpenAPI schema for a running backend is at{" "}
        <code>/docs</code>, with every request and response model in full. For
        anything else, mail{" "}
        <a href={`mailto:${developers.supportEmail}`}>
          {developers.supportEmail}
        </a>{" "}
        — the people who wrote the API answer it.
      </p>
    </DocsShell>
  );
}
