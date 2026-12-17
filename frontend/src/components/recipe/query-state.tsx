"use client";

import { CloudOff, Loader2, RefreshCw, SearchX } from "lucide-react";
import Link from "next/link";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="grid min-h-[50vh] place-items-center text-sm text-muted-foreground">
      <span className="flex items-center gap-3">
        <Loader2 className="size-5 animate-spin text-terracotta" aria-hidden="true" />
        {label}
      </span>
    </div>
  );
}

export function LoadError({ error, onRetry }: { error: Error; onRetry: () => void }) {
  const missing = error instanceof ApiError && error.status === 404;
  const Icon = missing ? SearchX : CloudOff;
  return (
    <div className="grid min-h-[50vh] place-items-center px-5 text-center">
      <div className="max-w-md">
        <span className="mx-auto grid size-20 place-items-center rounded-full bg-sand text-maroon">
          <Icon className="size-9" aria-hidden="true" />
        </span>
        <h1 className="mt-7 text-3xl text-maroon">{missing ? "This page was never written down" : "We couldn’t load this"}</h1>
        <p role="alert" className="mt-4 leading-relaxed text-muted-foreground">{error.message}</p>
        {missing ? (
          <Link href="/dashboard" className={cn(buttonVariants(), "mt-7 h-12 rounded-full px-6")}>Back to the cookbook</Link>
        ) : (
          <Button className="mt-7 h-12 rounded-full px-6" onClick={onRetry}>
            <RefreshCw aria-hidden="true" /> Try again
          </Button>
        )}
      </div>
    </div>
  );
}

/** Inline message for a change that didn't save. */
export function SaveError({ error, className }: { error: Error | null; className?: string }) {
  if (!error) return null;
  return <p role="alert" className={cn("text-sm text-destructive", className)}>That didn’t save. {error.message}</p>;
}
