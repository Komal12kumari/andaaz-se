"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Heart, Loader2, Plus, RefreshCw, ScanSearch, Search, SearchX, Users, Video } from "lucide-react";
import Link from "next/link";
import { useState, useSyncExternalStore } from "react";
import { EmptyState } from "@/components/recipe/empty-state";
import { LoadError, Loading } from "@/components/recipe/query-state";
import { useJobs, useRecipes } from "@/hooks/use-recipes";
import { jobStatusLabel } from "@/features/processing/job-view";
import { RecipeCard } from "@/components/recipe/recipe-card";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { getHealth } from "@/services/health";
import type { SavedRecipe } from "@/types/recipe";

function greetingFor(hour: number) {
  if (hour < 12) return "Suprabhat";
  if (hour < 17) return "Namaste";
  return "Shubh sandhya";
}

const noSubscribe = () => () => {};

function BackendStatus() {
  const { data, isPending, isError, isFetching, refetch } = useQuery({
    queryKey: ["health"],
    queryFn: getHealth,
    retry: false,
  });
  const label = isFetching || isPending
    ? "Checking backend…"
    : isError
      ? "Backend unreachable"
      : `Backend online · ${data.mode} mode`;
  return (
    <div className="flex items-center gap-2 text-xs text-muted-foreground" role="status" data-testid="backend-status">
      {isFetching ? (
        <Loader2 className="size-3.5 animate-spin" aria-hidden="true" />
      ) : (
        <span className={cn("size-2 rounded-full", isError ? "bg-destructive" : "bg-olive")} aria-hidden="true" />
      )}
      {label}
      <button type="button" onClick={() => void refetch()} disabled={isFetching} aria-label="Check backend again" className="grid size-9 place-items-center rounded-full hover:bg-muted">
        <RefreshCw className="size-3.5" aria-hidden="true" />
      </button>
    </div>
  );
}

function ProcessingJobs() {
  const { data, error, refetch } = useJobs();
  if (error && !data) {
    return (
      <div role="alert" className="text-sm text-destructive">
        Couldn’t load processing jobs. {error.message}{" "}
        <button type="button" className="min-h-10 underline" onClick={() => void refetch()}>Try again</button>
      </div>
    );
  }
  if (!data) return <p role="status" className="text-sm text-muted-foreground">Loading jobs…</p>;
  if (data.length === 0) {
    return <EmptyState Icon={Video} title="No videos are being processed" text="When you preserve a recipe, its processing job appears here." />;
  }
  return (
    <ul className="divide-y rounded-2xl border bg-card" data-testid="job-list">
      {data.map((job) => (
        <li key={job.id}>
          <Link href={`/jobs/${job.id}`} className="flex items-center gap-4 px-5 py-4 transition-colors hover:bg-muted/50">
            <span className="grid size-11 shrink-0 place-items-center rounded-full bg-sand text-maroon">
              <Video className="size-5" aria-hidden="true" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate font-heading text-lg text-charcoal">{job.recipe_title}</span>
              <span className="block text-xs text-muted-foreground">{jobStatusLabel[job.status]}</span>
            </span>
            <ArrowRight className="size-4 text-terracotta-deep" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

const selectClass = "h-11 w-full rounded-full border border-input bg-card px-4 text-sm text-charcoal sm:w-auto";

export function DashboardView() {
  const { data, error, refetch } = useRecipes();
  return (
    <>
      {data ? (
        <Cookbook recipes={data} />
      ) : error ? (
        <LoadError error={error} onRetry={() => void refetch()} />
      ) : (
        <Loading label="Opening your cookbook…" />
      )}
      <footer className="mx-auto max-w-6xl border-t px-5 py-4">
        <BackendStatus />
      </footer>
    </>
  );
}

function Cookbook({ recipes }: { recipes: SavedRecipe[] }) {
  const waiting = recipes
    .map((r) => ({ recipe: r, count: r.interpretations.filter((i) => !r.decisions[i.id]).length }))
    .filter((x) => x.count > 0);
  const waitingCount = waiting.reduce((n, x) => n + x.count, 0);
  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState("");
  const [cook, setCook] = useState("");
  const [favoritesOnly, setFavoritesOnly] = useState(false);
  const favoriteCount = recipes.filter((r) => r.favorite).length;
  // Computed on the client so the visitor's local time is used.
  const greeting = useSyncExternalStore(noSubscribe, () => greetingFor(new Date().getHours()), () => "Namaste");

  const cuisines = [...new Set(recipes.map((r) => r.cuisine))].sort();
  const cooks = [...new Map(recipes.map((r) => [r.cook.name, r.cook])).values()];
  const needle = query.trim().toLowerCase();
  const visible = recipes.filter(
    (r) =>
      (!cuisine || r.cuisine === cuisine) &&
      (!cook || r.cook.name === cook) &&
      (!favoritesOnly || r.favorite) &&
      (!needle ||
        [r.title, r.title_hi, r.summary, r.cook.name, ...r.ingredients.map((i) => i.name)]
          .filter(Boolean)
          .join(" ")
          .toLowerCase()
          .includes(needle)),
  );
  const filtered = Boolean(needle || cuisine || cook || favoritesOnly);

  function clearFilters() {
    setQuery("");
    setCuisine("");
    setCook("");
    setFavoritesOnly(false);
  }

  return (
    <>
      <main className="mx-auto max-w-6xl px-5 py-12">
        <div className="flex flex-col gap-6 md:flex-row md:items-end md:justify-between">
          <div>
            <h1 className="text-4xl text-maroon sm:text-5xl">{greeting}.</h1>
            <p className="mt-3 text-muted-foreground">
              Your family cookbook, with six sample recipes to explore. Everything you change is saved on your Virasat server.
            </p>
          </div>
          <Link href="/upload" className={cn(buttonVariants(), "h-12 shrink-0 rounded-full px-6")}>
            <Plus aria-hidden="true" />
            Upload new recipe
          </Link>
        </div>

        {waiting.length > 0 && (
          <Link href={`/recipes/${waiting[0].recipe.id}/understood`} data-testid="waiting-review" className="group mt-10 flex flex-col gap-4 rounded-3xl bg-maroon p-6 text-ivory transition-shadow hover:shadow-lg sm:flex-row sm:items-center">
            <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-turmeric text-charcoal">
              <ScanSearch className="size-6" aria-hidden="true" />
            </span>
            <span className="flex-1">
              <span className="block font-heading text-2xl">{waitingCount === 1 ? "1 instruction is" : `${waitingCount} instructions are`} waiting for your family</span>
              <span className="mt-1 block text-sm text-ivory/80">Start with {waiting[0].recipe.title}. See what AI understood, and tell it if it’s right.</span>
            </span>
            <span className="inline-flex items-center gap-2 text-sm font-medium text-turmeric">
              Review <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden="true" />
            </span>
          </Link>
        )}

        <section aria-labelledby="recipes-heading" className="mt-14 scroll-mt-24">
          <h2 id="recipes-heading" className="text-3xl text-charcoal">Recently preserved</h2>
          <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center">
            <label className="relative flex-1 sm:min-w-64">
              <span className="sr-only">Search recipes</span>
              <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search dishes, ingredients or people" className="h-11 w-full rounded-full border border-input bg-card pl-11 pr-4 text-sm" />
            </label>
            <select aria-label="Filter by cuisine" value={cuisine} onChange={(e) => setCuisine(e.target.value)} className={selectClass}>
              <option value="">All cuisines</option>
              {cuisines.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <select aria-label="Filter by family member" value={cook} onChange={(e) => setCook(e.target.value)} className={selectClass}>
              <option value="">Everyone</option>
              {cooks.map((c) => (
                <option key={c.name} value={c.name}>
                  {c.relation}, {c.name}
                </option>
              ))}
            </select>
            <button type="button" aria-pressed={favoritesOnly} onClick={() => setFavoritesOnly(!favoritesOnly)} className={cn("inline-flex h-11 items-center justify-center gap-2 rounded-full border px-4 text-sm transition-colors", favoritesOnly ? "border-maroon bg-maroon text-white" : "border-input bg-card text-charcoal hover:border-terracotta")}>
              <Heart className="size-4" aria-hidden="true" />
              Favourites ({favoriteCount})
            </button>
            {filtered && (
              <button type="button" onClick={clearFilters} className="h-11 px-3 text-sm text-terracotta-deep underline underline-offset-4">
                Clear
              </button>
            )}
          </div>

          <div className="mt-8">
            {visible.length > 0 ? (
              <div className="grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
                {visible.map((r) => (
                  <RecipeCard key={r.id} recipe={r} />
                ))}
              </div>
            ) : favoritesOnly && favoriteCount === 0 ? (
              <EmptyState Icon={Heart} title="No favourites yet" text="Tap the heart on any recipe and it will wait for you here." />
            ) : (
              <EmptyState Icon={SearchX} title="Nothing on this shelf" text="No recipes match those filters. Try another dish, ingredient or family member." />
            )}
          </div>
        </section>

        <div className="mt-16 grid gap-12 lg:grid-cols-2">
          <section aria-labelledby="collections-heading">
            <h2 id="collections-heading" className="text-3xl text-charcoal">Family collections</h2>
            <ul className="mt-6 divide-y rounded-2xl border bg-card">
              {cooks.map((c) => {
                const count = recipes.filter((r) => r.cook.name === c.name).length;
                return (
                  <li key={c.name}>
                    <button
                      type="button"
                      onClick={() => {
                        clearFilters();
                        setCook(c.name);
                        document.getElementById("recipes-heading")?.scrollIntoView();
                      }}
                      className="flex w-full items-center gap-4 px-5 py-4 text-left transition-colors hover:bg-muted/50"
                    >
                      <span className="grid size-11 place-items-center rounded-full bg-sand text-maroon">
                        <Users className="size-5" aria-hidden="true" />
                      </span>
                      <span className="flex-1">
                        <span className="block font-heading text-lg text-charcoal">{c.relation}’s kitchen</span>
                        <span className="block text-xs text-muted-foreground">{c.name}</span>
                      </span>
                      <span className="text-sm text-muted-foreground">
                        {count} {count === 1 ? "recipe" : "recipes"}
                      </span>
                    </button>
                  </li>
                );
              })}
            </ul>
          </section>

          <section aria-labelledby="jobs-heading">
            <h2 id="jobs-heading" className="text-3xl text-charcoal">Processing jobs</h2>
            <div className="mt-6">
              <ProcessingJobs />
            </div>
          </section>
        </div>
      </main>
    </>
  );
}
