import type { Metadata } from "next";
import { AppShell } from "@/components/layout/app-shell";
import { VaultView } from "@/features/vault/vault-view";

export const metadata: Metadata = { title: "Family vault" };

export default function VaultPage() {
  return (
    <AppShell>
      <VaultView />
    </AppShell>
  );
}
