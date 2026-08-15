import { Icon } from "@/components/icons";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { docsConsole, docsNav } from "@/content/developers";
import { site } from "@/content/site";

/**
 * Shell for the reading pages under /developers. The dashboard is a signed-in
 * tool and gets ConsoleShell instead.
 *
 * The section nav is server-rendered from `docsNav` with the current page passed
 * down, so there is no client-side router subscription and no JavaScript at all
 * on the reading pages — only the copy buttons ship any.
 *
 * On narrow screens the nav becomes a horizontal snap rail above the content
 * rather than a hamburger: the items fit, and a reader scanning for "Webhooks"
 * shouldn't have to open a menu to find out it exists.
 */
export function DocsShell({
  current,
  title,
  intro,
  children,
}: {
  /** href of the page being rendered — marks the active nav item. */
  current: string;
  title: string;
  intro: string;
  children: React.ReactNode;
}) {
  const index = docsNav.findIndex((item) => item.href === current);
  const next = index >= 0 ? docsNav[index + 1] : undefined;

  // Breadcrumbs, for the trail Google shows under a docs result in place of a
  // bare URL. Every reading page is exactly two levels deep, and the labels are
  // the ones in the nav beside it, so the trail matches what a reader sees.
  // The overview *is* the second level, so it stops there rather than
  // listing itself twice.
  const crumbs = [
    { name: "Developers", href: "/developers" },
    ...(current === "/developers" || index < 0
      ? []
      : [{ name: docsNav[index].label, href: current }]),
  ];

  const breadcrumbJsonLd = {
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    itemListElement: crumbs.map((crumb, i) => ({
      "@type": "ListItem",
      position: i + 1,
      name: crumb.name,
      // trailingSlash is on, so this is the URL actually served — and the one
      // the page's own canonical points at.
      item: `${site.url}${crumb.href}/`,
    })),
  };

  return (
    <>
      <SiteHeader overHero={false} />
      <main id="main" className="pt-20">
        <div className="page grid gap-x-14 gap-y-8 py-12 lg:grid-cols-[13.5rem_minmax(0,1fr)] lg:py-20">
          <DocsNav current={current} />

          <div className="min-w-0">
            <p className="flex items-center gap-2 text-micro font-bold uppercase tracking-[0.08em] text-signal">
              <Icon name="code" size={16} strokeWidth={2} />
              Developers
            </p>
            <h1 className="mt-3 max-w-[18ch] text-h2 text-ink">{title}</h1>
            <p className="measure mt-4 text-lead text-secondary">{intro}</p>

            <hr className="mt-9 border-border" />
            <div className="prose-soma mt-9">{children}</div>

            {next && (
              <a
                href={next.href}
                className="group mt-14 flex items-center justify-between gap-6 rounded-card border border-border p-5 transition-colors duration-200 hover:border-signal"
              >
                <span className="min-w-0">
                  <span className="block text-micro font-semibold text-muted">
                    Next
                  </span>
                  <span className="mt-1 block text-lead font-extrabold tracking-[-0.02em] text-ink">
                    {next.label}
                  </span>
                  <span className="mt-1 block text-small text-secondary">
                    {next.blurb}
                  </span>
                </span>
                <Icon
                  name="arrowRight"
                  size={20}
                  strokeWidth={2.2}
                  className="flex-none text-signal transition-transform duration-200 ease-[var(--ease-out-quart)] group-hover:translate-x-1"
                />
              </a>
            )}
          </div>
        </div>
      </main>
      <SiteFooter />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(breadcrumbJsonLd) }}
      />
    </>
  );
}

function DocsNav({ current }: { current: string }) {
  return (
    <nav
      aria-label="Developer documentation"
      className="lg:sticky lg:top-28 lg:self-start"
    >
      {/* One treatment at both sizes: a pill that fills with tint when it is the
          page you're on. Importance moves heavier and darker, never sideways
          into an accent stripe. */}
      <ul className="scroll-rail -mx-[var(--space-gutter)] flex gap-1.5 overflow-x-auto px-[var(--space-gutter)] pb-1 lg:mx-0 lg:flex-col lg:overflow-visible lg:px-0 lg:pb-0">
        {docsNav.map((item) => {
          const active = item.href === current;
          return (
            <li key={item.href} className="flex-none lg:flex-auto">
              <a
                href={item.href}
                aria-current={active ? "page" : undefined}
                className={`block whitespace-nowrap rounded-field px-3.5 py-2.5 text-small transition-colors duration-150 lg:whitespace-normal ${
                  active
                    ? "bg-tint font-extrabold text-tint-ink"
                    : "font-semibold text-secondary hover:bg-soft hover:text-ink"
                }`}
              >
                {item.label}
              </a>
            </li>
          );
        })}

        {/* The way out of the docs, not the last thing in them. Sits in the same
            rail so it's found from any page, but separated and arrow-ended so
            it never reads as the next chapter. On the mobile snap rail the
            divider becomes vertical and it stays the rightmost item — still
            last, still visibly a different kind of thing. */}
        <li className="ml-1.5 flex-none border-l border-divider pl-1.5 lg:ml-0 lg:mt-2 lg:border-l-0 lg:border-t lg:pl-0 lg:pt-2">
          <a
            href={docsConsole.href}
            className="group flex items-center gap-1.5 whitespace-nowrap rounded-field px-3.5 py-2.5 text-small font-bold text-signal transition-colors duration-150 hover:bg-tint"
          >
            {docsConsole.label}
            <Icon
              name="arrowRight"
              size={16}
              strokeWidth={2.2}
              className="flex-none transition-transform duration-200 ease-[var(--ease-out-quart)] group-hover:translate-x-0.5"
            />
          </a>
        </li>
      </ul>
    </nav>
  );
}
