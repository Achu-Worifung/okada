import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Not found",
  robots: { index: false, follow: false },
};

/**
 * The 404 for an unmatched URL, anywhere.
 *
 * Plain, and deliberately so — this replaced a branded page that rendered the
 * site header and footer, for two reasons that turned out to be one decision.
 *
 * **It was leaking.** Next bundles the nearest `not-found` boundary into every
 * route's payload, so our name, our social links and a "Ride with OkadaDrop"
 * line were shipping inside the tracking page a fleet's customer opens and
 * inside the fleet's own console. Never on screen; always in the bytes.
 *
 * **Branding it per request costs the whole site.** The obvious fix was to read
 * the tenant header and pick — our page on our domain, a plain one on a
 * fleet's. Reading a header makes this component dynamic, and because every
 * route inherits it, that made **every page dynamic**: the marketing site went
 * from statically generated to server-rendered on each request. Styling one
 * error page is not worth that, so the choice is a page that names nobody and
 * a site that stays static.
 *
 * It still wears whatever tokens the surrounding layout set, so on a fleet's
 * subdomain it is in their colours, and on ours it is in ours.
 */
export default function NotFound() {
  return (
    <main
      id="main"
      className="page flex min-h-[70dvh] flex-col items-center justify-center py-16 text-center"
    >
      <h1 className="text-h2 text-ink">Not found</h1>
      <p className="measure mt-3 text-body text-secondary">
        That link doesn&rsquo;t point at anything. Check it and try again.
      </p>
      <Link
        href="/"
        className="mt-8 inline-flex h-12 items-center rounded-button bg-signal px-5 text-small font-bold text-white transition-colors hover:bg-[#00693c]"
      >
        Back to the start
      </Link>
    </main>
  );
}
