import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";
import { TrackView } from "@/components/tracking/track-view";
import { brandTokens } from "@/lib/branding";
import { API_BASE_URL } from "@/lib/backend";
import type { PublicTracking } from "@/lib/api";

/**
 * The page a recipient opens.
 *
 * Server-rendered for the same reason the console's layout is: the fleet's
 * colours have to be in the first byte. A recipient in Accra opening a link
 * from Acme Couriers must not see our green for a beat first — that flash is
 * the whole white-label promise breaking in front of the one audience that
 * should never learn we exist.
 *
 * Deliberately **not** under the console shell. The middleware exempts
 * `/track` from the sign-in gate, because this reader has no account and never
 * will; sending somebody waiting for a parcel to a login form would be the
 * worst possible version of this feature.
 *
 * `/track` itself keeps its lookup form and its `?id=` query. A tracking SMS is
 * read days after it is sent, so every link already sitting in somebody's
 * phone goes on working — and gets the fleet's colours too, since the branding
 * rides on the tracking payload rather than on the URL.
 */

export const dynamic = "force-dynamic";

async function load(reference: string): Promise<PublicTracking | null> {
  try {
    const response = await fetch(
      `${API_BASE_URL}/track/${encodeURIComponent(reference)}/public`,
      { cache: "no-store" },
    );
    if (!response.ok) return null;
    return (await response.json()) as PublicTracking;
  } catch {
    // The API being briefly unreachable is not a missing delivery. Fall
    // through to the client, which renders the lookup form and retries —
    // a recipient refreshing is a better outcome than a 404 telling them
    // their package does not exist.
    return null;
  }
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ reference: string }>;
}): Promise<Metadata> {
  const { reference } = await params;
  const data = await load(reference);
  const fleet = data?.fleet?.display_name;
  return {
    title: fleet ? `Your ${fleet} delivery` : "Track your delivery",
    // Never indexed: the reference is the entire credential, so a search engine
    // holding these URLs would be handing out other people's deliveries.
    robots: { index: false, follow: false },
  };
}

export default async function TrackedDeliveryPage({
  params,
}: {
  params: Promise<{ reference: string }>;
}) {
  const { reference } = await params;
  if (!reference) notFound();

  const data = await load(reference);
  const tokens = data?.fleet ? brandTokens(data.fleet.primary_color) : {};
  const css = Object.entries(tokens)
    .map(([name, value]) => `${name}:${value}`)
    .join(";");

  return (
    <>
      {css && (
        // Safe to interpolate: every value came out of `brandTokens`, which
        // only ever emits `#rrggbb` it built itself from a parsed colour.
        <style dangerouslySetInnerHTML={{ __html: `:root{${css}}` }} />
      )}
      <main id="main" className="page py-12 sm:py-16">
        <header className="mx-auto max-w-[720px]">
          <p className="text-micro font-bold uppercase tracking-[0.08em] text-signal">
            {data?.fleet?.display_name ?? "Delivery"}
          </p>
          <h1 className="mt-2 text-h2 text-ink">Your delivery</h1>
          {data?.fleet?.support_phone && (
            <p className="mt-2 text-small text-secondary">
              Questions? Call{" "}
              <a
                href={`tel:${data.fleet.support_phone}`}
                className="font-bold text-signal hover:underline"
              >
                {data.fleet.support_phone}
              </a>
              .
            </p>
          )}
        </header>
        <div className="mt-8">
          {/* TrackView reads search params for the older `?id=` shape. */}
          <Suspense fallback={<div className="mx-auto h-14 max-w-[720px] rounded-field bg-soft" />}>
            <TrackView initialReference={reference} initialData={data} />
          </Suspense>
        </div>
      </main>
    </>
  );
}
