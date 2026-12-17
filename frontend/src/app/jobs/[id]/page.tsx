import type { Metadata } from "next";
import { AppShell } from "@/components/layout/app-shell";
import { JobView } from "@/features/processing/job-view";

export const metadata: Metadata = { title: "Processing" };

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return (
    <AppShell>
      <JobView id={(await params).id} />
    </AppShell>
  );
}
