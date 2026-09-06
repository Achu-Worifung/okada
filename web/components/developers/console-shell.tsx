import { Icon } from "@/components/icons";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import type { IconName } from "@/components/icons";

/**
 * Shell for the site's signed-in tools — the pages that are a tool rather than
 * a document.
 *
 * Deliberately not DocsShell. The reading pages are public, static and meant to
 * be moved through in order, so they get a section rail, a measure-capped prose
 * column and a "next chapter" card. None of that is true here: these pages are
 * signed-in, noindex, and somewhere a user returns to on purpose rather than
 * arrives at by reading. So it drops the rail, widens the column past the
 * reading measure, and offers one way back out instead of a sequence.
 *
 * The eyebrow and the way back are **props**, not constants. This shell serves
 * two audiences with nothing in common — an API partner and a market seller —
 * and the seller dashboard spent its first release captioned "Developer
 * account" with a button to the API docs, which is the single loudest way to
 * tell someone a product was not built for them.
 */
export function ConsoleShell({
  title,
  intro,
  eyebrow,
  back,
  children,
}: {
  title: string;
  /** One line, not the docs' full orientation paragraph. */
  intro: string;
  /** Who this console belongs to, in the reader's own words. */
  eyebrow: { icon: IconName; label: string };
  /** The one way out, pointing somewhere this audience actually wants. */
  back: { href: string; label: string };
  children: React.ReactNode;
}) {
  return (
    <>
      <SiteHeader overHero={false} />
      <main id="main" className="pt-20">
        {/* Full-bleed soft band: the cheapest way to say "you have left the
            documentation" without a second shadow or a dark SaaS sidebar. */}
        <div className="border-b border-border bg-soft">
          <div className="page flex flex-wrap items-end justify-between gap-x-8 gap-y-5 py-9 lg:py-12">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-micro font-bold uppercase tracking-[0.08em] text-signal">
                <Icon name={eyebrow.icon} size={16} strokeWidth={2} />
                {eyebrow.label}
              </p>
              <h1 className="mt-3 text-h2 text-ink">{title}</h1>
              <p className="measure mt-3 text-body text-secondary">{intro}</p>
            </div>

            <a
              href={back.href}
              className="group inline-flex h-11 flex-none items-center gap-1.5 rounded-field border border-border bg-surface px-4 text-small font-bold text-secondary transition-colors duration-150 hover:border-signal hover:text-ink"
            >
              <Icon
                name="chevronLeft"
                size={18}
                strokeWidth={2.2}
                className="transition-transform duration-200 ease-[var(--ease-out-quart)] group-hover:-translate-x-0.5"
              />
              {back.label}
            </a>
          </div>
        </div>

        {/* Wider than the 62ch reading measure — key cards and delivery rows are
            scannable records, not prose. Nested rather than a max-w on .page
            itself, which already owns that property. */}
        <div className="page py-11 lg:py-14">
          <div className="mx-auto max-w-[64rem]">{children}</div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
