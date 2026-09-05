import type { Metadata } from "next";
import { Dashboard } from "@/components/developers/dashboard";

export const metadata: Metadata = {
  title: "Developer dashboard",
  description:
    "Create a OkadaDrop developer account, mint and revoke Partner API keys, and point your delivery webhooks.",
  alternates: { canonical: "/developers/dashboard" },
  // Nothing here is worth indexing, and the signed-in view is per-account.
  robots: { index: false, follow: true },
};

/**
 * The page imposes no chrome of its own. Which shell this wears depends on
 * whether there's a session, and only the browser knows that — see
 * {@link Dashboard}.
 */
export default function DashboardPage() {
  return (
    <>
      {/* The only page on this site that genuinely cannot work without JS —
          it is a live client of the API. Say so rather than leaving a
          permanent "Loading…" that never resolves. Standalone chrome because
          the shell above it is chosen client-side. */}
      <noscript>
        <div className="page py-16">
          <div className="mx-auto max-w-[34rem] text-center">
            <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
              The dashboard needs JavaScript — it talks to the OkadaDrop API from
              your browser. The documentation pages work without it, and you can
              manage keys entirely from the API itself.
            </p>
            <a
              href="/developers"
              className="mt-5 inline-block text-small font-bold text-secondary underline decoration-border underline-offset-2"
            >
              Back to the documentation
            </a>
          </div>
        </div>
      </noscript>
      <Dashboard />
    </>
  );
}
