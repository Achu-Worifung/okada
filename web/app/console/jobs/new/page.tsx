import type { Metadata } from "next";
import { CreateJob } from "@/components/console/jobs/create";

export const metadata: Metadata = {
  title: "Book a job",
  robots: { index: false, follow: false },
};

export default function NewJobPage() {
  return (
    <div className="py-8 sm:py-10">
      <header>
        <h1 className="text-h2 text-ink">Book a job</h1>
        <p className="measure mt-2 text-body text-secondary">
          For the ones that come in by phone or over the counter. Your riders
          get offered it the moment you book it.
        </p>
      </header>
      <div className="mt-6">
        <CreateJob />
      </div>
    </div>
  );
}
