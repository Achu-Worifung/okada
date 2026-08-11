import type { Metadata } from "next";
import { ConsoleShell } from "@/components/developers/console-shell";
import { Dashboard } from "@/components/developers/dashboard";

export const metadata: Metadata = {
  title: "Developer dashboard",
  description:
    "Create a OkadaDrop developer account, mint and revoke Partner API keys, and point your delivery webhooks.",
  alternates: { canonical: "/developers/dashboard" },
  // Nothing here is worth indexing, and the signed-in view is per-account.
  robots: { index: false, follow: true },
};

export default function DashboardPage() {
  return (
    <ConsoleShell
      title="Dashboard"
      intro="Mint the keys your servers authenticate with, and see what they've booked. No approval step — you can be making live API calls in a minute."
      eyebrow={{ icon: "key", label: "Developer account" }}
      back={{ href: "/developers", label: "Documentation" }}
    >
      {/* The only page on this site that genuinely cannot work without JS —
          it is a live client of the API. Say so rather than leaving a
          permanent "Loading…" that never resolves. */}
      <noscript>
        <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
          The dashboard needs JavaScript — it talks to the OkadaDrop API from your
          browser. The documentation pages work without it. You can also
          manage keys entirely from the API itself.
        </p>
      </noscript>
      <Dashboard />
    </ConsoleShell>
  );
}
