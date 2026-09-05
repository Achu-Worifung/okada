import type { Metadata } from "next";
import { headers } from "next/headers";
import { BrandedNotFound } from "@/components/branded-not-found";
import { TENANT_HEADER } from "@/lib/console-headers";

export const metadata: Metadata = {
  title: "Not found",
  robots: { index: false, follow: false },
};

/**
 * The 404 for an unmatched URL, anywhere.
 *
 * Next bundles the nearest `not-found` boundary into **every** route's
 * payload, which is how the branded 404 — it renders the site header and
 * footer — came to be shipping our name, our social links and a "Ride with
 * OkadaDrop" line inside the tracking page a fleet's customer opens, and
 * inside the fleet's own console. None of it was on screen; all of it was in
 * the bytes.
 *
 * So the branding is chosen per request rather than baked in. On our own
 * domain a wrong turn still lands on the full page it always did. On a fleet's
 * subdomain — their console, and the tracking link their customer follows — it
 * is an accurate sentence that names nobody, wearing whatever colours the
 * surrounding layout has already set.
 */
export default async function NotFound() {
  // A tenant subdomain if the middleware named one. Reading a header makes
  // this dynamic, which is the point: a statically rendered 404 would have to
  // pick one of the two audiences and be wrong for the other.
  const onATenant = Boolean((await headers()).get(TENANT_HEADER));

  if (onATenant) {
    return (
      <main
        id="main"
        className="page flex min-h-[60dvh] items-center justify-center py-16"
      >
        <div className="text-center">
          <h1 className="text-h3 text-ink">Not found</h1>
          <p className="measure mx-auto mt-2 text-body text-secondary">
            That link doesn&rsquo;t point at anything. Check it and try again.
          </p>
        </div>
      </main>
    );
  }
  return <BrandedNotFound />;
}
