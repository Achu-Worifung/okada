import Link from "next/link";
import type { Metadata } from "next";
import { VerifyEmail } from "@/components/verify-email";
import { site } from "@/content/site";

export const metadata: Metadata = {
  title: "Confirm your email",
  description: `Confirm the email address on your ${site.name} developer account.`,
  alternates: { canonical: "/verify-email" },
  // A one-time landing for a link only its recipient has. Nothing to index, and
  // nothing to follow — every link on it goes to a signed-in surface.
  robots: { index: false, follow: false },
};

/**
 * The page a confirmation link opens. All of the work is client-side — the
 * token lives in the query string and is spent against the API from the
 * browser, so this stays a static file like the rest of the site.
 */
export default function VerifyEmailPage() {
  return (
    <>
      <noscript>
        <div className="page py-16">
          <div className="mx-auto max-w-[34rem] text-center">
            <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
              Confirming your email needs JavaScript — this page talks to the
              {" "}{site.name} API from your browser. Open this link in another
              browser, or ask for a new one from your dashboard.
            </p>
            <Link
              href="/"
              className="mt-5 inline-block text-small font-bold text-secondary underline decoration-border underline-offset-2"
            >
              Back to {site.name}
            </Link>
          </div>
        </div>
      </noscript>
      <VerifyEmail />
    </>
  );
}
