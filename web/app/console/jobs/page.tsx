import type { Metadata } from "next";
import Link from "next/link";
import { JobsList } from "@/components/console/jobs/list";

export const metadata: Metadata = {
  title: "Jobs",
  robots: { index: false, follow: false },
};

export default function JobsPage() {
  return (
    <div className="py-8 sm:py-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-h2 text-ink">Jobs</h1>
          <p className="measure mt-2 text-body text-secondary">
            Everything your fleet is carrying, has carried, or could not.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            href="/console/jobs/import"
            className="inline-flex h-11 items-center rounded-button border border-border px-4 text-small font-bold text-ink transition-colors hover:bg-soft"
          >
            Import a spreadsheet
          </Link>
          <Link
            href="/console/jobs/new"
            className="inline-flex h-11 items-center rounded-button bg-signal px-4 text-small font-bold text-white transition-colors hover:bg-[#00693c]"
          >
            Book a job
          </Link>
        </div>
      </header>

      <div className="mt-6">
        <JobsList />
      </div>
    </div>
  );
}
