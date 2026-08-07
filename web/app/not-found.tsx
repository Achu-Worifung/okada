import type { Metadata } from "next";
import Link from "next/link";
import { Icon } from "@/components/icons";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { nav, site } from "@/content/site";

export const metadata: Metadata = {
  title: "Page not found",
  description: "That page has taken a wrong turn. Here's the way back.",
  // A 404 should never be indexed, whatever URL led here.
  robots: { index: false, follow: true },
};

/**
 * Custom 404.
 *
 * Rendered by Next.js for any unmatched route (and by notFound()). It reuses
 * the site's field drench — the same surface as the hero and the download CTA
 * — so a wrong turn still lands somewhere that reads as OkadaDrop, with the
 * header, footer and a short list of real destinations to get moving again.
 */
export default function NotFound() {
  return (
    <>
      <SiteHeader />
      <main
        id="main"
        className="on-field relative isolate flex min-h-[100svh] flex-col overflow-hidden bg-field text-on-field"
      >
        <Backdrop />

        <div className="page flex flex-1 flex-col items-center justify-center py-32 text-center sm:py-40">
          <p className="reveal inline-flex items-center gap-2.5 rounded-full border border-field-line bg-field-raise px-3.5 py-1.5 text-micro font-bold tracking-[0.02em] text-on-field-secondary">
            <Icon
              name="alert"
              size={15}
              strokeWidth={2.4}
              className="text-signal-bright"
            />
            Error 404
          </p>

          <p
            className="reveal mt-8 text-display font-extrabold leading-none text-signal-bright"
            style={{ "--i": 1 } as React.CSSProperties}
          >
            404
          </p>

          <h1
            className="reveal mt-6 text-h2 text-on-field"
            style={{ "--i": 2 } as React.CSSProperties}
          >
            This page took a wrong turn.
          </h1>

          <p
            className="reveal measure mx-auto mt-6 text-lead text-on-field-secondary"
            style={{ "--i": 3 } as React.CSSProperties}
          >
            The link may be broken or the page may have moved. Let&rsquo;s get you
            back on route.
          </p>

          <div
            className="reveal mt-10 flex flex-wrap items-center justify-center gap-3"
            style={{ "--i": 4 } as React.CSSProperties}
          >
            <Link
              href="/"
              className="group inline-flex h-14 items-center gap-2 rounded-button bg-signal-bright px-6 text-body font-bold text-field transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] hover:bg-[#5ce49f] active:scale-[0.97]"
            >
              Back to home
              <Icon
                name="arrowRight"
                size={20}
                strokeWidth={2.2}
                className="transition-transform duration-300 ease-[var(--ease-out-quart)] group-hover:translate-x-0.5"
              />
            </Link>
            <Link
              href="/track"
              className="group inline-flex h-14 items-center gap-2 rounded-[13px] border border-field-line-hi px-6 text-body font-bold text-on-field transition-colors duration-200 hover:border-signal-bright hover:text-signal-bright"
            >
              <Icon name="search" size={18} strokeWidth={2.2} />
              Track a delivery
            </Link>
          </div>

          <nav
            aria-label="Helpful links"
            className="reveal mt-14 w-full border-t border-field-line pt-8"
            style={{ "--i": 5 } as React.CSSProperties}
          >
            <p className="text-micro font-bold uppercase tracking-[0.12em] text-on-field-muted">
              Or try one of these
            </p>
            <ul className="mt-5 flex flex-wrap items-center justify-center gap-x-7 gap-y-3">
              {nav.map((item) => (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    className="text-small font-semibold text-on-field-secondary transition-colors duration-150 hover:text-signal-bright"
                  >
                    {item.label}
                  </Link>
                </li>
              ))}
              <li>
                <a
                  href={`mailto:${site.supportEmail}`}
                  className="text-small font-semibold text-on-field-secondary transition-colors duration-150 hover:text-signal-bright"
                >
                  Contact support
                </a>
              </li>
            </ul>
          </nav>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}

/** Faint route traces in the field's own hue — the same texture as the hero. */
function Backdrop() {
  return (
    <div
      className="pointer-events-none absolute inset-0 -z-10 overflow-hidden"
      aria-hidden="true"
    >
      <svg
        className="absolute -right-[10%] -top-[18%] h-[150%] w-[120%] text-field-line lg:-right-[18%] lg:w-[80%]"
        viewBox="0 0 600 700"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        preserveAspectRatio="xMidYMid slice"
      >
        <path d="M-40 620h180V400h190V190h150V-40" opacity=".55" />
        <path d="M-40 470h90V300h250V80h300" opacity=".4" />
        <path d="M60 740V520h230V320h180V60h190" opacity=".3" />
        <path d="M-40 250h140V70h220v-140" opacity=".25" />
      </svg>
      <div
        className="absolute inset-x-0 bottom-0 h-56"
        style={{
          background: "linear-gradient(to top, var(--color-field), transparent)",
        }}
      />
    </div>
  );
}
