import type { Metadata } from "next";
import { SellerConsole } from "@/components/seller/console";

export const metadata: Metadata = {
  title: "Seller dashboard",
  description:
    "Set up your OkadaDrop store, manage your catalog, and work your incoming orders. We find a rider and handle every delivery.",
  alternates: { canonical: "/seller" },
  // Per-account, signed-in surface — nothing to index.
  robots: { index: false, follow: true },
};

/**
 * The page imposes no chrome of its own. Which shell this wears depends on
 * whether there's a session, and only the browser knows that — see
 * {@link SellerConsole}.
 */
export default function SellerPage() {
  return (
    <>
      {/* A live client of the API — genuinely cannot work without JS, so say so
          rather than leaving a permanent blank screen. Standalone chrome
          because the shell above it is chosen client-side. */}
      <noscript>
        <div className="page py-16">
          <div className="mx-auto max-w-[34rem] text-center">
            <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
              The seller dashboard needs JavaScript — it talks to the OkadaDrop
              API from your browser.
            </p>
            <a
              href="/"
              className="mt-5 inline-block text-small font-bold text-secondary underline decoration-border underline-offset-2"
            >
              Back to OkadaDrop
            </a>
          </div>
        </div>
      </noscript>
      <SellerConsole />
    </>
  );
}
