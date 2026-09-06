import type { Metadata } from "next";
import { TeamView } from "@/components/console/team/view";

export const metadata: Metadata = {
  title: "Team",
  robots: { index: false, follow: false },
};

export default function TeamPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Team</h1>
        <p className="measure mt-2 text-body text-secondary">
          Who can get into this console, what they can do, and where you are
          signed in.
        </p>
      </header>
      <div className="mt-6">
        <TeamView />
      </div>
    </div>
  );
}
