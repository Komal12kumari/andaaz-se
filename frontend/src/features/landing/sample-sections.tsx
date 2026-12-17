"use client";

import { RefreshCw } from "lucide-react";
import { DemoBadge } from "@/components/recipe/badges";
import { Cover } from "@/components/recipe/cover";
import { RecipeCard } from "@/components/recipe/recipe-card";
import { Button } from "@/components/ui/button";
import { AndaazDemo } from "@/features/landing/andaaz-demo";
import { useSamples } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";

function Placeholder({ error, onRetry }: { error: Error | null; onRetry: () => void }) {
  return (
    <div className="mt-6 rounded-2xl border border-dashed bg-card/60 px-6 py-10 text-center text-sm text-muted-foreground" role="status">
      {error ? (
        <>
          <p>The sample recipes couldn’t be loaded. {error.message}</p>
          <Button variant="outline" className="mt-4 h-11 rounded-full px-5" onClick={onRetry}>
            <RefreshCw aria-hidden="true" /> Try again
          </Button>
        </>
      ) : (
        "Loading sample recipes…"
      )}
    </div>
  );
}

export function AndaazExample() {
  const { data, error, refetch } = useSamples();
  return data ? <AndaazDemo items={data[0].interpretations} /> : <Placeholder error={error} onRetry={() => void refetch()} />;
}

export function FeaturedRecipes() {
  const { data, error, refetch } = useSamples();
  if (!data) return <Placeholder error={error} onRetry={() => void refetch()} />;
  return (
    <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
      {data.map((r) => (
        <RecipeCard key={r.id} recipe={r} />
      ))}
    </div>
  );
}

export function Checkpoints() {
  const { data } = useSamples();
  const halwa = data?.[0];
  return (
    <section id="checkpoints" className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-20 lg:grid-cols-2">
      <div className="relative aspect-[4/3] overflow-hidden rounded-3xl border">
        <Cover art="halwa" title="Gajar ka halwa" sizes="(min-width: 1024px) 50vw, 100vw" />
        <DemoBadge className="absolute left-4 top-4" />
      </div>
      <div>
        <p className="text-xs font-medium uppercase tracking-[0.22em] text-terracotta-deep">Visual cooking checkpoints</p>
        <h2 className="mt-4 text-4xl text-charcoal sm:text-5xl">“Jab rang aisa ho jaye”</h2>
        <p className="mt-5 leading-relaxed text-muted-foreground">
          Some instructions only make sense if you can see them. Checkpoints tie each one to the second it was shown, so you know what “aisa” looks like before the milk goes in.
        </p>
        {halwa && (
          <ol className="mt-8 divide-y border-y">
            {halwa.steps.filter((s) => s.checkpoint).slice(0, 4).map((s) => (
              <li key={s.order} className="flex gap-5 py-4">
                <span className="w-12 shrink-0 font-medium tabular-nums text-terracotta-deep">{formatTimestamp(s.start_s)}</span>
                <span className="text-sm leading-relaxed text-charcoal">{s.checkpoint}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
