import { Icon } from "@/components/icons";
import { SectionHeading } from "@/components/section-heading";
import { features } from "@/content/site";

/**
 * Features.
 *
 * Two lead tiles at different widths and in different visual worlds (one on
 * white, one drenched), then three supporting features in a lighter,
 * borderless treatment. Deliberately not a six-up grid of identical cards.
 */
export function Features() {
  const [live, brand] = features.lead_features;

  return (
    <section id="features" className="section-y bg-surface">
      <div className="page">
        <SectionHeading heading={features.heading} lead={features.lead} />

        <div className="mt-14 grid gap-5 lg:grid-cols-12 lg:gap-6">
          {/* Wide tile — live status, with the app's real state changes. */}
          <article
            className="reveal rounded-card border border-border bg-surface p-7 sm:p-9 lg:col-span-7"
            style={{ "--i": 1 } as React.CSSProperties}
          >
            <IconChip name={live.icon} />
            <h3 className="mt-6 text-h3 text-ink">{live.title}</h3>
            <p className="measure mt-3 text-body text-secondary">{live.body}</p>
            <StatusFeed />
          </article>

          {/* Narrow tile — drenched, carrying the white-label story: the
              message and link a fleet's customer actually receives. */}
          <article
            className="reveal on-field flex flex-col rounded-card bg-field p-7 text-on-field sm:p-9 lg:col-span-5"
            style={{ "--i": 2 } as React.CSSProperties}
          >
            <IconChip name={brand.icon} tone="field" />
            <h3 className="mt-6 text-h3 text-on-field">{brand.title}</h3>
            <p className="measure mt-3 text-body text-on-field-secondary">
              {brand.body}
            </p>
            <BrandedLink />
          </article>

          {/* Supporting features: hairline-topped, no card. A different
              affordance, so the eye reads them as secondary. */}
          {features.supporting.map((f, i) => (
            <article
              key={f.id}
              className="reveal border-t-2 border-ink pt-6 lg:col-span-4"
              style={{ "--i": i + 1 } as React.CSSProperties}
            >
              <div className="flex items-center gap-3">
                <Icon name={f.icon} size={22} className="text-signal" />
                <h3 className="text-h3 text-ink">{f.title}</h3>
              </div>
              <p className="mt-3 max-w-[38ch] text-body text-secondary">{f.body}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}

function IconChip({
  name,
  tone = "light",
}: {
  name: Parameters<typeof Icon>[0]["name"];
  tone?: "light" | "field";
}) {
  return (
    <span
      className={`grid h-12 w-12 place-items-center rounded-field ${
        tone === "field"
          ? "bg-field-raise-2 text-signal-bright"
          : "bg-tint text-signal"
      }`}
    >
      <Icon name={name} size={24} strokeWidth={1.9} />
    </span>
  );
}

const FEED = [
  { label: "Rider found", note: "Yaw accepted", time: "10:19", state: "done" },
  { label: "Picked up", note: "Osu, Oxford Street", time: "10:24", state: "done" },
  { label: "In transit", note: "3.1 km to go", time: "now", state: "active" },
] as const;

function StatusFeed() {
  return (
    <ol className="mt-8 flex flex-col gap-2" aria-label="Example delivery updates">
      {FEED.map((row, i) => {
        const active = row.state === "active";
        return (
          <li
            key={row.label}
            className={`flex items-center gap-3.5 rounded-field px-3.5 py-3 ${
              active ? "border border-tint-border bg-tint" : "bg-soft"
            }`}
            style={{ "--i": i } as React.CSSProperties}
          >
            <span
              className={`grid h-7 w-7 flex-none place-items-center rounded-full ${
                active ? "bg-signal text-white" : "bg-surface text-signal"
              }`}
            >
              <Icon
                name={active ? "bike" : "check"}
                size={14}
                strokeWidth={active ? 2.2 : 3}
              />
            </span>
            <span className="min-w-0 flex-1">
              <span
                className={`block text-small font-bold ${active ? "text-tint-ink" : "text-ink"}`}
              >
                {row.label}
              </span>
              <span
                className={`block text-micro ${active ? "text-tint-ink" : "text-muted"}`}
              >
                {row.note}
              </span>
            </span>
            <span
              className={`flex-none text-micro font-bold tabular-nums ${
                active ? "text-tint-ink" : "text-muted"
              }`}
            >
              {row.time}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

/**
 * The message a fleet's customer receives — their name, their link, their
 * status. Our name appears nowhere, which is the whole point of the tile.
 */
function BrandedLink() {
  return (
    <div className="mt-8 rounded-field border border-field-line bg-field-raise p-5">
      <div className="flex items-start gap-3">
        <span className="grid h-9 w-9 flex-none place-items-center rounded-full bg-field-raise-2 text-small font-extrabold text-signal-bright">
          AC
        </span>
        <div className="min-w-0">
          <p className="text-small font-bold text-on-field">Acme Couriers</p>
          <p className="mt-1 text-small text-on-field-secondary">
            Your delivery is on the way. Track it live:
          </p>
          <p className="mt-1 truncate text-small font-bold text-signal-bright">
            acme.co/track/K4P2
          </p>
        </div>
      </div>
      <p className="mt-4 flex items-center gap-2 text-micro font-bold text-signal-bright">
        <Icon name="check" size={14} strokeWidth={3} />
        No mention of us, anywhere
      </p>
    </div>
  );
}
