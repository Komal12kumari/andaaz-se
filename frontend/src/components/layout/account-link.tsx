"use client";

import Link from "next/link";
import { useState } from "react";
import { useHealth } from "@/hooks/use-recipes";
import { endSession, hasSession } from "@/services/api";

const style = "inline-flex min-h-11 items-center text-sm text-charcoal hover:text-terracotta-deep";

export function AccountLink() {
  const { data: health } = useHealth();
  const [state, setState] = useState<"idle" | "pending" | "failed">("idle");

  // health only arrives in the browser, so localStorage is safe to read once it has.
  if (!health?.accounts || !hasSession()) return <Link href="/sign-in" className={style}>Sign in</Link>;

  async function signOut() {
    setState("pending");
    try {
      await endSession();
      // A full load, so nothing from this cookbook stays in memory.
      window.location.replace("/sign-in");
    } catch {
      setState("failed");
    }
  }

  return (
    <div className="flex items-center gap-3">
      {state === "failed" && <span role="alert" className="text-xs text-destructive">Couldn’t sign out. Try again.</span>}
      <button type="button" onClick={signOut} disabled={state === "pending"} className={style}>
        {state === "pending" ? "Signing out…" : "Sign out"}
      </button>
    </div>
  );
}
