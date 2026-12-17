import type { Metadata } from "next";
import { AppShell } from "@/components/layout/app-shell";
import { UploadView } from "@/features/upload/upload-view";

export const metadata: Metadata = { title: "Preserve a recipe" };

export default function UploadPage() {
  return (
    <AppShell>
      <UploadView />
    </AppShell>
  );
}
