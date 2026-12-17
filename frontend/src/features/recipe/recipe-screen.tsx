"use client";

import { Clapperboard, PencilLine, RotateCcw, Trash2, Video } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { AppShell } from "@/components/layout/app-shell";
import { LoadError, Loading, SaveError } from "@/components/recipe/query-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { CookingMode } from "@/features/cooking/cooking-mode";
import { Understood } from "@/features/understood/understood";
import { useBinActions, useJobs, useRecipe, useRecipeActions, useStartJob, useVideoUrl } from "@/hooks/use-recipes";
import { cookLabel } from "@/lib/recipe-view";
import { cn } from "@/lib/utils";
import type { SavedRecipe } from "@/types/recipe";
import { EditDialog, RecipeView } from "./recipe-view";

type View = "details" | "understood" | "cook";

function OriginalVideo({ recipe }: { recipe: SavedRecipe }) {
  const { data: url, error, refetch } = useVideoUrl(recipe.id, recipe.has_video);
  const [unplayable, setUnplayable] = useState(false);
  if (!recipe.has_video) return null;
  return (
    <div className="overflow-hidden rounded-2xl border bg-card">
      {url ? (
        <video data-testid="stored-video" src={url} controls playsInline preload="metadata" className="aspect-video w-full bg-black" onError={() => setUnplayable(true)} />
      ) : (
        <div className="grid aspect-video place-items-center bg-sand text-sm text-muted-foreground">
          {error ? (
            <div className="px-5 text-center">
              <p role="alert">{error.message}</p>
              <Button variant="outline" className="mt-3 h-11 rounded-full px-5" onClick={() => void refetch()}>Try again</Button>
            </div>
          ) : (
            "Loading video…"
          )}
        </div>
      )}
      {unplayable && <p role="alert" className="p-4 text-xs text-maroon">The video is saved, but this browser can’t play it.</p>}
    </div>
  );
}

function DraftView({ recipe }: { recipe: SavedRecipe }) {
  const router = useRouter();
  const jobs = useJobs();
  const startJob = useStartJob();
  const { remove } = useRecipeActions(recipe.id);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const job = jobs.data?.find((j) => j.recipe_id === recipe.id);

  return (
    <main className="mx-auto max-w-6xl px-5 py-8 sm:py-12">
      <div className="grid items-start gap-10 lg:grid-cols-[1.1fr_.9fr]">
        <OriginalVideo recipe={recipe} />
        <div>
          <span className="inline-flex rounded-full bg-sand px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-maroon">Video saved</span>
          <h1 className="mt-4 text-4xl text-maroon sm:text-5xl">{recipe.title}</h1>
          <p className="mt-3 text-sm text-muted-foreground">As made by {cookLabel(recipe.cook)} · {recipe.cuisine} · {recipe.language}</p>
          {recipe.family_story && (
            <blockquote className="mt-6 whitespace-pre-line border-l-2 border-turmeric pl-5 font-heading text-lg italic leading-relaxed text-charcoal">
              {recipe.family_story}
            </blockquote>
          )}
          <div className="mt-7 rounded-2xl bg-sand p-5">
            <h2 className="flex items-center gap-2 text-xl text-charcoal"><Clapperboard className="size-5 text-maroon" aria-hidden="true" /> No recipe yet</h2>
            <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
              The original video is safely stored. A recipe appears here once processing, including the AI steps, has finished.
            </p>
            {job ? (
              <Link href={`/jobs/${job.id}`} className={cn(buttonVariants(), "mt-4 h-11 rounded-full px-5")}>View processing status</Link>
            ) : (
              <Button className="mt-4 h-11 rounded-full px-5" disabled={startJob.isPending || !jobs.data}
                onClick={() => startJob.mutate(recipe.id, { onSuccess: (j) => router.push(`/jobs/${j.id}`) })}>
                Start processing
              </Button>
            )}
            <SaveError error={startJob.error} className="mt-3" />
          </div>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button variant="outline" className="h-11 rounded-full bg-card px-4" onClick={() => setEditing(true)}><PencilLine aria-hidden="true" /> Edit</Button>
            <Button variant="outline" className="h-11 rounded-full bg-card px-4" onClick={() => setDeleting(true)}><Trash2 aria-hidden="true" /> Delete</Button>
          </div>
        </div>
      </div>

      <EditDialog recipe={recipe} open={editing} onClose={() => setEditing(false)} />
      <Dialog open={deleting} onOpenChange={setDeleting}>
        <DialogContent className="p-6">
          <DialogTitle className="text-2xl text-maroon">Delete {recipe.title}?</DialogTitle>
          <DialogDescription>It moves to Recently deleted in your family vault. The video is kept until you delete the recipe forever.</DialogDescription>
          <SaveError error={remove.error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" className="h-11 rounded-full px-4" onClick={() => setDeleting(false)}>Keep it</Button>
            <Button className="h-11 rounded-full px-5" disabled={remove.isPending} onClick={() => remove.mutate(undefined, { onSuccess: () => router.push("/vault") })}>Delete recipe</Button>
          </div>
        </DialogContent>
      </Dialog>
    </main>
  );
}

function Deleted({ recipe }: { recipe: SavedRecipe }) {
  const { restore } = useBinActions();
  return (
    <main className="grid min-h-[50vh] place-items-center px-5 text-center">
      <div className="max-w-md">
        <span className="mx-auto grid size-20 place-items-center rounded-full bg-sand text-maroon"><Trash2 className="size-9" aria-hidden="true" /></span>
        <h1 className="mt-7 text-3xl text-maroon">{recipe.title} is in Recently deleted</h1>
        <p className="mt-4 text-muted-foreground">Restore it to see it again.</p>
        <div className="mt-7 flex flex-wrap justify-center gap-2">
          <Button className="h-12 rounded-full px-6" disabled={restore.isPending} onClick={() => restore.mutate(recipe.id)}><RotateCcw aria-hidden="true" /> Restore recipe</Button>
          <Link href="/vault" className={cn(buttonVariants({ variant: "outline" }), "h-12 rounded-full bg-card px-6")}>Open the vault</Link>
        </div>
        <SaveError error={restore.error} className="mt-4" />
      </div>
    </main>
  );
}

function NotGenerated({ recipe }: { recipe: SavedRecipe }) {
  return (
    <main className="grid min-h-[50vh] place-items-center px-5 text-center">
      <div className="max-w-md">
        <span className="mx-auto grid size-20 place-items-center rounded-full bg-sand text-maroon"><Video className="size-9" aria-hidden="true" /></span>
        <h1 className="mt-7 text-3xl text-maroon">This recipe hasn’t been written yet</h1>
        <p className="mt-4 text-muted-foreground">The video for {recipe.title} is saved, but it hasn’t been turned into steps yet.</p>
        <Link href={`/recipes/${recipe.id}`} className={cn(buttonVariants(), "mt-7 h-12 rounded-full px-6")}>Back to the video</Link>
      </div>
    </main>
  );
}

/** Loads one of the current user's recipes and renders the requested view of it. */
export function RecipeScreen({ id, view }: { id: string; view: View }) {
  const { data: recipe, error, refetch } = useRecipe(id);

  if (!recipe) {
    return <AppShell>{error ? <LoadError error={error} onRetry={() => void refetch()} /> : <Loading label="Opening the recipe…" />}</AppShell>;
  }
  if (recipe.deleted_at) return <AppShell><Deleted recipe={recipe} /></AppShell>;
  if (recipe.status === "draft") {
    return <AppShell>{view === "details" ? <DraftView recipe={recipe} /> : <NotGenerated recipe={recipe} />}</AppShell>;
  }
  if (view === "cook") return <CookingMode recipe={recipe} />;
  return <AppShell>{view === "understood" ? <Understood recipe={recipe} /> : <RecipeView recipe={recipe} />}</AppShell>;
}
