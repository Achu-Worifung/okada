import type { Metadata } from "next";
import { JobDetailView } from "@/components/console/jobs/detail";

export const metadata: Metadata = {
  title: "Job",
  robots: { index: false, follow: false },
};

export default async function JobPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return (
    <div className="py-8 sm:py-10">
      <JobDetailView jobId={id} />
    </div>
  );
}
