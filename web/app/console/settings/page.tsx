import type { Metadata } from "next";
import { SettingsView } from "@/components/console/settings/view";

export const metadata: Metadata = {
  title: "Settings",
  robots: { index: false, follow: false },
};

export default function SettingsPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Settings</h1>
        <p className="measure mt-2 text-body text-secondary">
          Your rate card, your dispatch tuning, and the accounts we send on.
        </p>
      </header>
      <div className="mt-6">
        <SettingsView />
      </div>
    </div>
  );
}
