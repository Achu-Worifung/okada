import type { Metadata } from "next";
import { BillingView } from "@/components/console/billing/view";

export const metadata: Metadata = {
  title: "Billing",
  robots: { index: false, follow: false },
};

export default function BillingPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Billing</h1>
        <p className="measure mt-2 text-body text-secondary">
          Your plan, this period&rsquo;s usage, and how to settle it.
        </p>
      </header>
      <div className="mt-6">
        <BillingView />
      </div>
    </div>
  );
}
