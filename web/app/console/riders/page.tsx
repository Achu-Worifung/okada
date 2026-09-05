import type { Metadata } from "next";
import { RidersView } from "@/components/console/riders/list";

export const metadata: Metadata = {
  title: "Riders",
  robots: { index: false, follow: false },
};

export default function RidersPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Riders</h1>
        <p className="measure mt-2 text-body text-secondary">
          Your roster and your wage ledger. Your riders, your licence, your money.
        </p>
      </header>
      <div className="mt-6">
        <RidersView />
      </div>
    </div>
  );
}
