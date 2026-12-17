import type { Metadata } from "next";
import { AppShell } from "@/components/layout/app-shell";
import { ProcessingPreview } from "@/features/processing/processing-preview";

export const metadata: Metadata = { title: "Processing preview" };

export default function ProcessingPage() {
  return (
    <AppShell>
      <ProcessingPreview />
    </AppShell>
  );
}
