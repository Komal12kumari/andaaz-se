"use client";

import { BookHeart, FolderHeart, FolderPlus, Heart, Plus, RotateCcw, Search, SearchX, Trash2, Users, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Cover } from "@/components/recipe/cover";
import { EmptyState } from "@/components/recipe/empty-state";
import { LoadError, Loading, SaveError } from "@/components/recipe/query-state";
import { useBinActions, useCollectionActions, useCollections, useRecipes } from "@/hooks/use-recipes";
import { RecipeCard } from "@/components/recipe/recipe-card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { cookLabel } from "@/lib/recipe-view";
import { cn } from "@/lib/utils";
import type { SavedRecipe } from "@/types/recipe";

type Tab = "recipes" | "family" | "collections" | "favourites" | "deleted";
const tabs: { id: Tab; label: string; Icon: LucideIcon }[] = [
  { id: "recipes", label: "All recipes", Icon: BookHeart },
  { id: "family", label: "Family members", Icon: Users },
  { id: "collections", label: "Collections", Icon: FolderHeart },
  { id: "favourites", label: "Favourites", Icon: Heart },
  { id: "deleted", label: "Recently deleted", Icon: Trash2 },
];

const grid = "grid gap-6 sm:grid-cols-2 lg:grid-cols-3";

function Collections({ recipes }: { recipes: SavedRecipe[] }) {
  const query = useCollections();
  const { create, remove, setMember } = useCollectionActions();
  const collections = query.data ?? [];
  const [name, setName] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);
  const [removingId, setRemovingId] = useState<string | null>(null);
  const editing = collections.find((c) => c.id === editingId);
  const removing = collections.find((c) => c.id === removingId);

  if (!query.data) {
    return query.error ? <LoadError error={query.error} onRetry={() => void query.refetch()} /> : <Loading />;
  }

  return (
    <div>
      <form className="flex gap-2" onSubmit={(e) => {
        e.preventDefault();
        if (!name.trim() || create.isPending) return;
        create.mutate(name.trim(), { onSuccess: () => setName("") });
      }}>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={80} aria-label="New collection name" placeholder="For example: Diwali at Nani’s"
          className="h-12 min-w-0 flex-1 rounded-full border border-input bg-card px-5 text-base sm:max-w-sm" />
        <Button type="submit" className="h-12 rounded-full px-5" disabled={!name.trim() || create.isPending}><FolderPlus aria-hidden="true" /> Create</Button>
      </form>
      <SaveError error={create.error} className="mt-3" />

      {collections.length === 0 ? (
        <div className="mt-8"><EmptyState Icon={FolderHeart} title="No collections yet" text="Group recipes the way your family remembers them: a festival, a season, one person’s Sundays." /></div>
      ) : (
        <ul className={cn(grid, "mt-8")}>
          {collections.map((c) => {
            const inside = recipes.filter((r) => c.recipe_ids.includes(r.id));
            return (
              <li key={c.id} data-testid="collection" className="rounded-2xl border bg-card p-5 shadow-sm">
                <h3 className="text-2xl text-charcoal">{c.name}</h3>
                <p className="mt-1 text-xs text-muted-foreground">{inside.length} {inside.length === 1 ? "recipe" : "recipes"}</p>
                <ul className="mt-4 space-y-2">
                  {inside.map((r) => (
                    <li key={r.id}>
                      <Link href={`/recipes/${r.id}`} className="flex items-center gap-3 rounded-xl p-1 text-sm hover:bg-sand">
                        <span className="size-12 shrink-0 overflow-hidden rounded-lg"><Cover art={r.art} title="" sizes="48px" /></span>
                        {r.title}
                      </Link>
                    </li>
                  ))}
                </ul>
                <div className="mt-4 flex gap-2">
                  <Button variant="outline" className="h-10 rounded-full px-4" onClick={() => setEditingId(c.id)}><Plus aria-hidden="true" /> Choose recipes</Button>
                  <Button variant="ghost" size="icon-lg" className="rounded-full" aria-label={`Delete collection ${c.name}`} onClick={() => setRemovingId(c.id)}><Trash2 aria-hidden="true" /></Button>
                </div>
              </li>
            );
          })}
        </ul>
      )}

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditingId(null)}>
        <DialogContent className="max-h-[88dvh] overflow-y-auto p-6 sm:max-w-md">
          <DialogTitle className="text-2xl text-maroon">{editing?.name}</DialogTitle>
          <DialogDescription>Tick the recipes that belong here.</DialogDescription>
          <ul className="divide-y">
            {recipes.map((r) => (
              <li key={r.id}>
                <label className="flex min-h-12 cursor-pointer items-center gap-3">
                  <input type="checkbox" className="size-5 accent-[#a84a2b]" checked={editing?.recipe_ids.includes(r.id) ?? false} onChange={() => editing && setMember.mutate({ id: editing.id, recipeId: r.id, member: !editing.recipe_ids.includes(r.id) })} />
                  {r.title}
                </label>
              </li>
            ))}
          </ul>
          <SaveError error={setMember.error} />
          <Button className="h-11 rounded-full" disabled={setMember.isPending} onClick={() => setEditingId(null)}>Done</Button>
        </DialogContent>
      </Dialog>

      <Dialog open={!!removing} onOpenChange={(o) => !o && setRemovingId(null)}>
        <DialogContent className="p-6">
          <DialogTitle className="text-2xl text-maroon">Delete “{removing?.name}”?</DialogTitle>
          <DialogDescription>Only the collection is removed. The recipes in it stay in your vault.</DialogDescription>
          <SaveError error={remove.error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" className="h-11 rounded-full px-4" onClick={() => setRemovingId(null)}>Keep it</Button>
            <Button className="h-11 rounded-full px-5" disabled={remove.isPending} onClick={() => removing && remove.mutate(removing.id, { onSuccess: () => setRemovingId(null) })}>Delete collection</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}

function Bin({ deleted }: { deleted: SavedRecipe[] }) {
  const { restore, purge } = useBinActions();
  const [purging, setPurging] = useState<SavedRecipe | null>(null);
  if (deleted.length === 0) {
    return <EmptyState Icon={Trash2} title="Nothing deleted" text="Recipes you delete wait here, so a slip of the thumb doesn’t lose someone’s halwa." />;
  }
  return (
    <>
      <ul className="divide-y rounded-2xl border bg-card">
        {deleted.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-4 p-4">
            <span className="size-16 shrink-0 overflow-hidden rounded-xl"><Cover art={r.art} title="" sizes="64px" /></span>
            <span className="min-w-0 flex-1">
              <span className="block font-heading text-lg text-charcoal">{r.title}</span>
              <span className="block text-xs text-muted-foreground">{cookLabel(r.cook)}</span>
            </span>
            <span className="flex flex-wrap gap-2">
              <Button variant="outline" className="h-11 rounded-full px-4" disabled={restore.isPending} onClick={() => restore.mutate(r.id)}>
                <RotateCcw aria-hidden="true" /> Restore
              </Button>
              <Button variant="ghost" className="h-11 rounded-full px-4 text-destructive" onClick={() => { purge.reset(); setPurging(r); }}>
                Delete forever
              </Button>
            </span>
          </li>
        ))}
      </ul>
      <SaveError error={restore.error} className="mt-3" />
      <Dialog open={purging !== null} onOpenChange={(o) => !o && setPurging(null)}>
        <DialogContent className="p-6">
          <DialogTitle className="text-2xl text-maroon">Delete {purging?.title} forever?</DialogTitle>
          <DialogDescription>
            {purging?.has_video
              ? "This permanently removes the recipe, its original video and everything your family added to it. It can’t be undone."
              : "This permanently removes the recipe and everything your family added to it. It can’t be undone."}
          </DialogDescription>
          <SaveError error={purge.error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" className="h-11 rounded-full px-4" onClick={() => setPurging(null)}>Keep it</Button>
            <Button className="h-11 rounded-full px-5" disabled={purge.isPending} onClick={() => purging && purge.mutate(purging.id, { onSuccess: () => setPurging(null) })}>
              Delete forever
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}

export function VaultView() {
  const active = useRecipes();
  const bin = useRecipes(true);
  const error = active.error ?? bin.error;
  if (active.data && bin.data) return <Vault kept={active.data} deleted={bin.data} />;
  if (error) return <LoadError error={error} onRetry={() => { void active.refetch(); void bin.refetch(); }} />;
  return <Loading label="Opening the vault…" />;
}

function Vault({ kept, deleted }: { kept: SavedRecipe[]; deleted: SavedRecipe[] }) {
  const [tab, setTab] = useState<Tab>("recipes");
  const [query, setQuery] = useState("");
  const [cook, setCook] = useState<string | null>(null);
  const cooks = [...new Map(kept.map((r) => [r.cook.name, r.cook])).values()];

  const needle = query.trim().toLowerCase();
  const shown = (tab === "favourites" ? kept.filter((r) => r.favorite) : kept).filter(
    (r) =>
      (!cook || tab !== "recipes" || r.cook.name === cook) &&
      (!needle || [r.title, r.title_hi, r.summary, r.cook.name, r.cuisine, ...r.ingredients.map((i) => i.name)].filter(Boolean).join(" ").toLowerCase().includes(needle)),
  );

  return (
    <main className="mx-auto max-w-6xl px-5 py-10 sm:py-14">
      <p className="text-xs font-medium uppercase tracking-[0.22em] text-terracotta-deep">Family vault</p>
      <h1 className="mt-4 text-4xl text-maroon sm:text-5xl">Everything they taught you</h1>

      <div role="tablist" aria-label="Vault sections" className="-mx-5 mt-9 flex gap-2 overflow-x-auto px-5 pb-2">
        {tabs.map(({ id, label, Icon }) => (
          <button key={id} type="button" role="tab" aria-selected={tab === id} onClick={() => { setTab(id); setCook(null); }}
            className={cn("inline-flex min-h-11 shrink-0 items-center gap-2 rounded-full border px-4 text-sm transition-colors",
              tab === id ? "border-maroon bg-maroon text-white" : "bg-card text-charcoal hover:border-terracotta")}>
            <Icon className="size-4" aria-hidden="true" />
            {label}
            {id === "deleted" && deleted.length > 0 && <span className="rounded-full bg-sand px-1.5 text-[11px] text-maroon">{deleted.length}</span>}
          </button>
        ))}
      </div>

      <div role="tabpanel" className="mt-8">
        {(tab === "recipes" || tab === "favourites") && (
          <>
            <label className="relative block sm:max-w-md">
              <span className="sr-only">Search the vault</span>
              <Search className="pointer-events-none absolute left-4 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
              <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search dishes, ingredients or people" className="h-12 w-full rounded-full border border-input bg-card pl-11 pr-4 text-base" />
            </label>
            {cook && tab === "recipes" && (
              <p className="mt-4 flex items-center gap-2 text-sm text-charcoal">
                Cooked by {cook}
                <Button variant="ghost" className="h-10 text-terracotta-deep" onClick={() => setCook(null)}>Show everyone</Button>
              </p>
            )}
            <div className="mt-7">
              {shown.length > 0 ? (
                <div className={grid}>{shown.map((r) => <RecipeCard key={r.id} recipe={r} />)}</div>
              ) : tab === "favourites" && !needle ? (
                <EmptyState Icon={Heart} title="No favourites yet" text="Tap the heart on any recipe and it will wait for you here." />
              ) : kept.length === 0 ? (
                <EmptyState Icon={BookHeart} title="The shelves are empty" text="Every sample is in Recently deleted. You can restore them from there." />
              ) : (
                <EmptyState Icon={SearchX} title="Nothing on this shelf" text="No recipes match that. Try another dish, ingredient or person." />
              )}
            </div>
          </>
        )}

        {tab === "family" && (cooks.length > 0 ? (
          <ul className={grid}>
            {cooks.map((c) => {
              const theirs = kept.filter((r) => r.cook.name === c.name);
              return (
                <li key={c.name}>
                  <button type="button" onClick={() => { setTab("recipes"); setQuery(""); setCook(c.name); }}
                    className="group w-full overflow-hidden rounded-2xl border bg-card text-left shadow-sm transition-shadow hover:shadow-md">
                    <span className="grid h-32 grid-flow-col gap-px">
                      {theirs.slice(0, 2).map((r) => <span key={r.id} className="overflow-hidden"><Cover art={r.art} title="" /></span>)}
                    </span>
                    <span className="flex items-center gap-4 p-5">
                      <span aria-hidden="true" className="grid size-14 shrink-0 place-items-center rounded-full bg-maroon font-heading text-lg text-ivory">
                        {c.name.split(" ").map((w) => w[0]).join("")}
                      </span>
                      <span>
                        <span className="block font-heading text-xl text-charcoal">{c.relation}</span>
                        <span className="block text-xs text-muted-foreground">{c.name} · {theirs.length} {theirs.length === 1 ? "recipe" : "recipes"}</span>
                      </span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        ) : (
          <EmptyState Icon={Users} title="No one here yet" text="Family members appear once they have a recipe in the vault." />
        ))}

        {tab === "collections" && <Collections recipes={kept} />}

        {tab === "deleted" && <Bin deleted={deleted} />}
      </div>

      <div className="mt-12">
        <Link href="/upload" className={cn(buttonVariants(), "h-12 rounded-full px-6")}><Plus aria-hidden="true" /> Preserve another recipe</Link>
      </div>
    </main>
  );
}
