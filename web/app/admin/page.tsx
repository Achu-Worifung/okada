import type { Metadata } from "next";
import { AdminConsole } from "@/components/admin/console";

export const metadata: Metadata = {
  title: "Admin console",
  description: "OkadaDrop's Fleet OS platform console — provision fleets, bill them, and support their operation.",
  // Internal operations surface: never index it, and don't follow into it.
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return (
    <>
      {/* The console is a live client of the API and genuinely cannot work
          without JS. Say so rather than leaving a permanent blank screen. */}
      <noscript>
        <div className="mx-auto max-w-[26rem] p-8">
          <p className="rounded-field border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-semibold text-[#a3211e]">
            The admin console needs JavaScript — it talks to the OkadaDrop API from
            your browser.
          </p>
        </div>
      </noscript>
      <AdminConsole />
    </>
  );
}
