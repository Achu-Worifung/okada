import type { Metadata } from "next";
import { ImportJobs } from "@/components/console/jobs/import";

export const metadata: Metadata = {
  title: "Import jobs",
  robots: { index: false, follow: false },
};

export default function ImportJobsPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Import a spreadsheet</h1>
        <p className="measure mt-2 text-body text-secondary">
          Your morning&rsquo;s deliveries, however you already keep them. We
          check every row before anything is created.
        </p>
      </header>
      <div className="mt-6">
        <ImportJobs />
      </div>
    </div>
  );
}
