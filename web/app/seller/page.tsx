import type { Metadata } from "next";
import { ConsoleShell } from "@/components/developers/console-shell";
import { SellerConsole } from "@/components/seller/console";

export const metadata: Metadata = {
  title: "Seller dashboard",
  description:
    "Set up your OkadaDrop store, manage your catalog, and work your incoming orders. We find a rider and handle every delivery.",
  alternates: { canonical: "/seller" },
  // Per-account, signed-in surface — nothing to index.
  robots: { index: false, follow: true },
};

export default function SellerPage() {
  return (
    <ConsoleShell
      title="Seller dashboard"
      intro="Set up your store, add your items, and take orders. When you mark an order ready, we find a rider and deliver it — you just prepare it."
    >
      {/* A live client of the API — genuinely cannot work without JS, so say so
          rather than leaving a permanent blank screen. */}
      <noscript>
        <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
          The seller dashboard needs JavaScript — it talks to the OkadaDrop API
          from your browser.
        </p>
      </noscript>
      <SellerConsole />
    </ConsoleShell>
  );
}
