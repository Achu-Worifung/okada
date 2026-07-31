import { SectionHeading } from "@/components/section-heading";
import { testimonials } from "@/content/site";

/**
 * Testimonials.
 *
 * One quote is given real weight and the other three sit quietly beneath it,
 * rather than three equal cards competing for the same attention.
 *
 * Avatars are drawn from initials — no image files to source, break or swap,
 * and no stock portraits standing in for people who don't exist. Replace the
 * quotes in content/site.ts with permissioned ones before launch.
 */
export function Testimonials() {
  const { featured } = testimonials;

  return (
    <section className="section-y bg-surface">
      <div className="page">
        <SectionHeading heading={testimonials.heading} lead={testimonials.lead} />

        {/* Quote and attribution sit side by side above lg so the card fills
            its width instead of leaving half of it empty. */}
        <figure
          className="reveal mt-14 grid gap-8 rounded-card border border-tint-border bg-tint p-8 sm:p-12 lg:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)] lg:items-center lg:gap-16"
          style={{ "--i": 1 } as React.CSSProperties}
        >
          <blockquote className="text-h3 font-extrabold leading-[1.32] tracking-[-0.02em] text-balance text-tint-ink">
            <p>&ldquo;{featured.quote}&rdquo;</p>
          </blockquote>
          <figcaption className="flex items-center gap-4 lg:flex-col lg:items-start lg:gap-5">
            <Avatar name={featured.name} tone="tint" />
            <span>
              <span className="block text-body font-extrabold tracking-[-0.015em] text-ink lg:text-lead">
                {featured.name}
              </span>
              <span className="block text-small text-tint-ink">{featured.role}</span>
            </span>
          </figcaption>
        </figure>

        <div className="mt-6 grid gap-6 md:grid-cols-3">
          {testimonials.quotes.map((item, i) => (
            <figure
              key={item.name}
              className="reveal flex flex-col rounded-card border border-border p-7"
              style={{ "--i": i } as React.CSSProperties}
            >
              <blockquote className="flex-1 text-body text-secondary">
                <p>&ldquo;{item.quote}&rdquo;</p>
              </blockquote>
              <figcaption className="mt-7 flex items-center gap-3.5 border-t border-divider pt-5">
                <Avatar name={item.name} />
                <span className="min-w-0">
                  <span className="block truncate text-small font-extrabold text-ink">
                    {item.name}
                  </span>
                  <span className="block truncate text-micro text-muted">
                    {item.role}
                  </span>
                </span>
              </figcaption>
            </figure>
          ))}
        </div>
      </div>
    </section>
  );
}

function initials(name: string) {
  return name
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("");
}

function Avatar({ name, tone = "soft" }: { name: string; tone?: "soft" | "tint" }) {
  return (
    <span
      aria-hidden="true"
      className={`grid flex-none place-items-center rounded-full font-extrabold tracking-[-0.02em] ${
        tone === "tint"
          ? "h-14 w-14 bg-surface text-lead text-tint-ink"
          : "h-11 w-11 bg-tint text-small text-tint-ink"
      }`}
    >
      {initials(name)}
    </span>
  );
}
