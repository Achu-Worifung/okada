import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout } from "@/components/docs/primitives";
import { Icon } from "@/components/icons";
import { developers, overview } from "@/content/developers";
import { site } from "@/content/site";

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
    "payment_method": "cash"
  }'`;

export default function DevelopersPage() {
  return (
    <DocsShell
      current="/developers"
      title={overview.title}
      intro={overview.intro}
    >
      <div className="not-prose">
        <a
          href="/developers/dashboard"
          className="inline-flex h-12 items-center gap-2 rounded-button bg-signal px-6 text-small font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] transition-transform duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.97]"
        >
          Create a developer account
          <Icon name="arrowRight" size={18} strokeWidth={2.2} />
        </a>
        <p className="mt-3 text-small text-muted">
          Free, self-serve, no sales call. You get a key in about a minute.
        </p>
      </div>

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
      {overview.principles.map((principle) => (
        <div key={principle.title}>
          <h3>{principle.title}</h3>
          <p>{principle.body}</p>
        </div>
      ))}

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

      <h2>Your first two requests</h2>
      <p>
        With <code>SOMA_API_KEY</code> in your server&rsquo;s environment, this is
        the whole integration:
      </p>
      <CodeBlock code={QUICKSTART} lang="bash" title="curl" />

      <Callout title="Everything is server-side">
        A key books deliveries and spends real money. Keep it on your server, out
        of your repository, and never in a browser bundle or a mobile binary —
        anything shipped to a device can be read off it.
      </Callout>

      <h2>Getting help</h2>
      <p>
        The interactive OpenAPI schema for a running backend is at{" "}
        <code>/docs</code>, with every request and response model in full. For
        anything else, mail{" "}
        <a href={`mailto:${site.contactEmail}`}>{site.contactEmail}</a> — the
        people who wrote the API answer it.
      </p>
    </DocsShell>
  );
}
