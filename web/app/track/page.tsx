import type { Metadata } from "next";
import { Suspense } from "react";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { TrackView } from "@/components/tracking/track-view";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Track a package",
  description: `Follow a ${site.name} delivery across Accra from your browser — live status, the rider, and every step to the door. No app or sign-in needed.`,
  alternates: { canonical: "/track" },
};

export default function TrackPage() {
  return (
    <>
      <SiteHeader overHero={false} />
      <main id="main" className="pt-20">
        <div className="page py-16 lg:py-20">
          <div className="mx-auto max-w-[720px]">
            <h1 className="text-h2 text-ink">Track a package</h1>
            <p className="mt-4 text-lead text-secondary">
              Paste the tracking reference from your confirmation — or the link the
              sender shared — to follow the delivery in real time. No app, no
              account.
            </p>
          </div>
          <div className="mt-10">
            {/* useSearchParams needs a Suspense boundary in the app router. */}
            <Suspense fallback={<TrackFallback />}>
              <TrackView />
            </Suspense>
          </div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}

/** Matches the lookup form's footprint so the boundary doesn't jump. */
function TrackFallback() {
  return (
    <div className="mx-auto max-w-[720px]">
      <div className="h-14 rounded-field bg-soft" aria-hidden="true" />
    </div>
  );
}
