"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { ArrowRight, Check, ChefHat, Clock, Expand, Heart, MessageCircle, PencilLine, Play, ScanSearch, Share2, Trash2, Users } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { DemoBadge, SourceBadge } from "@/components/recipe/badges";
import { Cover } from "@/components/recipe/cover";
import { RecipeFrame } from "@/components/recipe/recipe-frame";
import { SaveError } from "@/components/recipe/query-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { AssistantSheet } from "@/features/assistant/assistant";
import { useRecipeActions } from "@/hooks/use-recipes";
import { formatDuration, formatTimestamp } from "@/lib/format";
import { cookLabel, resolveIngredients } from "@/lib/recipe-view";
import { cn } from "@/lib/utils";
import type { RecipeEdits, SavedRecipe, Step } from "@/types/recipe";
import { Player, type Segment } from "./player";
import { ReplayDialog } from "./replay-dialog";

const editSchema = z.object({
  title: z.string().trim().min(1, "Give the recipe a name").max(120, "Keep it under 120 characters"),
  summary: z.string().trim().max(400, "Keep it under 400 characters"),
  family_story: z.string().trim().max(3000, "Keep it under 3,000 characters"),
});

const field = "mt-2 w-full rounded-xl border border-input bg-white px-4 py-3 text-base";

export function EditDialog({ recipe, open, onClose }: { recipe: SavedRecipe; open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto p-6 sm:max-w-lg">
        <DialogTitle className="text-2xl text-maroon">Edit recipe</DialogTitle>
        <DialogDescription>The original spoken instructions can’t be edited.</DialogDescription>
        {open && <EditForm recipe={recipe} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  );
}

function EditForm({ recipe, onClose }: { recipe: SavedRecipe; onClose: () => void }) {
  const { update } = useRecipeActions(recipe.id);
  const { register, handleSubmit, formState: { errors } } = useForm<RecipeEdits>({
    resolver: zodResolver(editSchema),
    defaultValues: { title: recipe.title, summary: recipe.summary, family_story: recipe.family_story ?? "" },
  });
  return (
    <form noValidate className="space-y-4" onSubmit={handleSubmit((values) => update.mutate(values, { onSuccess: onClose }))}>
      <label className="block text-sm font-medium">
        Recipe name
        <input {...register("title")} className={field} aria-invalid={!!errors.title} />
        {errors.title && <span role="alert" className="mt-1 block text-xs font-normal text-destructive">{errors.title.message}</span>}
      </label>
      <label className="block text-sm font-medium">
        Short description
        <textarea {...register("summary")} rows={3} className={field} />
        {errors.summary && <span role="alert" className="mt-1 block text-xs font-normal text-destructive">{errors.summary.message}</span>}
      </label>
      <label className="block text-sm font-medium">
        Family story
        <textarea {...register("family_story")} rows={6} className={field} />
        {errors.family_story && <span role="alert" className="mt-1 block text-xs font-normal text-destructive">{errors.family_story.message}</span>}
      </label>
      <SaveError error={update.error} />
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" className="h-11 rounded-full px-4" onClick={onClose}>Cancel</Button>
        <Button type="submit" className="h-11 rounded-full px-6" disabled={update.isPending}>Save changes</Button>
      </div>
    </form>
  );
}

export function RecipeView({ recipe }: { recipe: SavedRecipe }) {
  const router = useRouter();
  const { id, checked, favorite } = recipe;
  const actions = useRecipeActions(id);

  const ingredients = resolveIngredients(recipe);
  const reviewed = recipe.interpretations.filter((i) => recipe.decisions[i.id]).length;
  const checkpoints = recipe.steps.filter((s) => s.checkpoint);

  const [segment, setSegment] = useState<Segment | null>(null);
  const [replay, setReplay] = useState<Segment | null>(null);
  const [zoom, setZoom] = useState<Step | null>(null);
  const [editing, setEditing] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [asking, setAsking] = useState(false);
  const nonce = useRef(0);
  const playerRef = useRef<HTMLElement>(null);

  const segmentFor = (step: Step): Segment => ({ start: step.start_s, end: step.end_s, nonce: ++nonce.current });
  function playStep(step: Step) {
    setSegment(segmentFor(step));
    playerRef.current?.scrollIntoView({ block: "center" });
  }

  const facts = [
    { Icon: Clock, label: "Preparation", value: formatDuration(recipe.prep_minutes) },
    { Icon: Clock, label: "Cooking", value: formatDuration(recipe.cook_minutes) },
    { Icon: Users, label: "Serves", value: recipe.servings?.toString() ?? "Not mentioned" },
  ];
  const pill = "h-11 rounded-full bg-card px-4";

  return (
    <main className="mx-auto max-w-6xl px-5 py-8 sm:py-12">
      <div className="grid items-center gap-10 lg:grid-cols-2">
        <div className="order-2 lg:order-1">
          {recipe.is_demo && <DemoBadge />}
          {recipe.title_hi && <p lang="hi" className="mt-5 font-hindi text-xl text-terracotta-deep">{recipe.title_hi}</p>}
          <h1 className="mt-2 text-4xl text-maroon sm:text-5xl">{recipe.title}</h1>
          <p className="mt-3 text-muted-foreground">{recipe.summary}</p>
          <div className="mt-6 flex items-center gap-4">
            <span aria-hidden="true" className="grid size-14 place-items-center rounded-full bg-maroon font-heading text-xl text-ivory">
              {recipe.cook.name.split(" ").map((w) => w[0]).join("")}
            </span>
            <p>
              <span className="block font-heading text-lg text-charcoal">As made by {cookLabel(recipe.cook)}</span>
              <span className="block text-xs text-muted-foreground">{recipe.cuisine} · {recipe.language}</span>
            </p>
          </div>
          {recipe.family_story && (
            <blockquote className="mt-6 border-l-2 border-turmeric pl-5 font-heading text-lg italic leading-relaxed text-charcoal">
              {recipe.family_story}
            </blockquote>
          )}
          <dl className="mt-7 grid grid-cols-3 gap-3 border-y py-5">
            {facts.map(({ Icon, label, value }) => (
              <div key={label}>
                <dt className="flex items-center gap-1.5 text-xs text-muted-foreground"><Icon className="size-3.5" aria-hidden="true" />{label}</dt>
                <dd className="mt-1.5 text-sm font-medium text-charcoal">{value}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <Link href={`/recipes/${id}/cook`} className={cn(buttonVariants(), "h-12 rounded-full px-7 text-base")}>
              <ChefHat aria-hidden="true" /> Start cooking
            </Link>
            <Button variant="outline" className="h-12 rounded-full bg-card px-6 text-base" onClick={() => setAsking(true)}>
              <MessageCircle aria-hidden="true" /> Ask about this recipe
            </Button>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="outline" className={pill} aria-pressed={favorite} disabled={actions.favorite.isPending} onClick={() => actions.favorite.mutate(!favorite)}>
              <Heart className={cn(favorite && "fill-terracotta text-terracotta")} aria-hidden="true" />
              {favorite ? "Favourited" : "Favourite"}
            </Button>
            <Button variant="outline" className={pill} onClick={() => setEditing(true)}>
              <PencilLine aria-hidden="true" /> Edit
            </Button>
            <Button variant="outline" className={pill} disabled title="Private share links need accounts, which arrive in Phase 8">
              <Share2 aria-hidden="true" /> Share <span className="text-[10px] uppercase tracking-wider">Phase 8</span>
            </Button>
            <Button variant="outline" className={pill} onClick={() => setDeleting(true)}>
              <Trash2 aria-hidden="true" /> Delete
            </Button>
          </div>
          <SaveError error={actions.favorite.error} className="mt-3" />
        </div>
        <div className="order-1 aspect-[4/3] overflow-hidden rounded-3xl border shadow-sm lg:order-2">
          <Cover art={recipe.art} title={recipe.title} sizes="(min-width: 1024px) 50vw, 100vw" priority />
        </div>
      </div>

      {recipe.interpretations.length > 0 && (
      <Link href={`/recipes/${id}/understood`} className="group mt-12 flex flex-col gap-5 rounded-3xl bg-maroon p-6 text-ivory transition-shadow hover:shadow-lg sm:flex-row sm:items-center sm:p-8">
        <span className="grid size-14 shrink-0 place-items-center rounded-2xl bg-turmeric text-charcoal">
          <ScanSearch className="size-7" aria-hidden="true" />
        </span>
        <span className="flex-1">
          <span className="block font-heading text-2xl">See what AI understood</span>
          <span className="mt-1 block text-sm text-ivory/80">
            {recipe.interpretations.length === 1 ? "1 moment was" : `${recipe.interpretations.length} moments were`} left to andaaz. {reviewed} reviewed by your family so far.
          </span>
        </span>
        <span className="inline-flex items-center gap-2 text-sm font-medium text-turmeric">
          Review the evidence <ArrowRight className="size-4 transition-transform group-hover:translate-x-1" aria-hidden="true" />
        </span>
      </Link>
      )}

      <p data-testid="provenance" className="mt-6 rounded-2xl bg-sand px-5 py-4 text-sm leading-relaxed text-charcoal">
        {recipe.is_demo
          ? "This is a hand-written sample showing the intended output. No video was processed and no AI model produced it. Timestamps are illustrative, and cover photos show the dish, not this family’s cooking."
          : "AI wrote this recipe from your video. Timestamps and the original-script speech come from the recording. Instructions, romanised text, translations and descriptions of what was seen are AI-generated and can be wrong, so check them against the video."}
      </p>

      <div className="mt-12 grid gap-12 lg:grid-cols-[.85fr_1.15fr]">
        <div className="space-y-10">
          <section aria-labelledby="ingredients-heading">
            <div className="flex items-baseline justify-between">
              <h2 id="ingredients-heading" className="text-3xl text-charcoal">Ingredients</h2>
              <span className="text-xs text-muted-foreground" data-testid="checked-count">{checked.length} of {ingredients.length} ready</span>
            </div>
            <ul className="mt-5 divide-y rounded-2xl border bg-card">
              {ingredients.map((i) => {
                const on = checked.includes(i.name);
                return (
                  <li key={i.name}>
                    <label className="flex cursor-pointer gap-4 px-4 py-4">
                      <input type="checkbox" checked={on} onChange={() => actions.check.mutate({ ingredient: i.name, checked: !on })} className="peer sr-only" />
                      <span aria-hidden="true" className={cn("mt-0.5 grid size-6 shrink-0 place-items-center rounded-lg border transition-colors peer-focus-visible:ring-2 peer-focus-visible:ring-ring", on ? "border-olive bg-olive text-white" : "border-input bg-white")}>
                        {on && <Check className="size-4" />}
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-baseline justify-between gap-3">
                          <span className={cn("font-medium text-charcoal", on && "line-through decoration-olive")}>{i.name}</span>
                          {i.name_hi && <span lang="hi" className="font-hindi text-sm text-muted-foreground">{i.name_hi}</span>}
                        </span>
                        <span className="mt-2 flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm text-muted-foreground">{i.quantity ?? "Quantity unknown"}</span>
                          <SourceBadge source={i.source} />
                        </span>
                        {i.family && (
                          <span data-testid="family-value" className="mt-2 block rounded-lg bg-olive/10 px-3 py-2 text-xs text-olive-deep">
                            Your family says: <strong>{i.family.value}</strong>
                            {i.family.about.toLowerCase() !== i.name.toLowerCase() && ` (for ${i.family.about.toLowerCase()})`}
                          </span>
                        )}
                      </span>
                    </label>
                  </li>
                );
              })}
            </ul>
            {checked.length > 0 && (
              <Button variant="ghost" className="mt-2 h-10" disabled={actions.clearChecked.isPending} onClick={() => actions.clearChecked.mutate()}>Clear checklist</Button>
            )}
            <SaveError error={actions.check.error ?? actions.clearChecked.error} className="mt-2" />
          </section>

          <section aria-labelledby="video-heading" ref={playerRef} className="lg:sticky lg:top-24">
            <h2 id="video-heading" className="mb-5 text-3xl text-charcoal">Original video</h2>
            <Player recipe={recipe} segment={segment} />
          </section>
        </div>

        <section aria-labelledby="steps-heading">
          <h2 id="steps-heading" className="text-3xl text-charcoal">Method</h2>
          <ol className="mt-5 space-y-5">
            {recipe.steps.map((s) => (
              <li key={s.order} className="rounded-2xl border bg-card p-5 sm:p-6">
                <div className="flex items-center justify-between">
                  <span className="font-heading text-3xl text-turmeric">{String(s.order).padStart(2, "0")}</span>
                  <button type="button" onClick={() => playStep(s)} aria-label={`Play step ${s.order} from ${formatTimestamp(s.start_s)}`}
                    className="inline-flex min-h-10 items-center gap-2 rounded-full border px-3 text-xs font-medium tabular-nums text-terracotta-deep transition-colors hover:border-terracotta">
                    <Play className="size-3.5" aria-hidden="true" />
                    {formatTimestamp(s.start_s)} to {formatTimestamp(s.end_s)}
                  </button>
                </div>
                <p className="mt-3 text-lg leading-relaxed text-charcoal">{s.instruction}</p>
                <dl className="mt-5 space-y-4 border-t pt-5 text-sm">
                  <div>
                    <dt><SourceBadge source="spoken" /></dt>
                    <dd className="mt-2">
                      {s.spoken.hindi && <span lang="hi" className="block font-hindi text-base text-maroon">{s.spoken.hindi}</span>}
                      <span className="mt-1 block italic text-charcoal">{s.spoken.hinglish}</span>
                      <span className="mt-1 block text-muted-foreground">{s.spoken.english}</span>
                    </dd>
                  </div>
                  {s.observed && (
                    <div>
                      <dt><SourceBadge source="observed" /></dt>
                      <dd className="mt-2 leading-relaxed text-muted-foreground">{s.observed}</dd>
                    </div>
                  )}
                  {s.inferred && (
                    <div>
                      <dt><SourceBadge source="inferred" /></dt>
                      <dd className="mt-2 leading-relaxed text-muted-foreground">{s.inferred}</dd>
                    </div>
                  )}
                </dl>
                {s.tip && (
                  <p className="mt-4 text-sm text-muted-foreground"><span className="font-medium text-charcoal">Tip: </span>{s.tip}</p>
                )}
              </li>
            ))}
          </ol>
        </section>
      </div>

      {checkpoints.length > 0 && (
        <section aria-labelledby="checkpoints-heading" className="mt-16">
          <h2 id="checkpoints-heading" className="text-3xl text-charcoal">Visual checkpoints</h2>
          <p className="mt-2 text-sm text-muted-foreground">How it should look before you move on.</p>
          <ul className="mt-6 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
            {checkpoints.map((s) => (
              <li key={s.order} className="overflow-hidden rounded-2xl border bg-card shadow-sm">
                <button type="button" onClick={() => setZoom(s)} className="group relative block w-full" aria-label={`Enlarge checkpoint for step ${s.order}`}>
                  <RecipeFrame recipe={recipe} time={s.end_s} progress={s.order / recipe.steps.length} />
                  <span className="absolute right-2 top-2 grid size-9 place-items-center rounded-full bg-white/90 text-maroon opacity-90 transition group-hover:scale-110">
                    <Expand className="size-4" aria-hidden="true" />
                  </span>
                </button>
                <div className="p-4">
                  <p className="text-sm leading-relaxed text-charcoal">{s.checkpoint}</p>
                  <Button variant="ghost" className="-ml-2 mt-2 h-10 text-terracotta-deep" onClick={() => setReplay(segmentFor(s))}>
                    <Play aria-hidden="true" /> Replay this moment
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <Dialog open={zoom !== null} onOpenChange={(o) => !o && setZoom(null)}>
        <DialogContent className="sm:max-w-3xl">
          <DialogTitle className="pr-8 text-xl">Step {zoom?.order} checkpoint</DialogTitle>
          {zoom && <RecipeFrame recipe={recipe} time={zoom.end_s} progress={zoom.order / recipe.steps.length} className="rounded-lg" />}
          <DialogDescription className="text-base text-charcoal">{zoom?.checkpoint}</DialogDescription>
        </DialogContent>
      </Dialog>

      <Dialog open={deleting} onOpenChange={setDeleting}>
        <DialogContent className="p-6">
          <DialogTitle className="text-2xl text-maroon">Delete {recipe.title}?</DialogTitle>
          <DialogDescription>It moves to Recently deleted in your family vault, and you can restore it from there.</DialogDescription>
          <SaveError error={actions.remove.error} />
          <div className="flex justify-end gap-2">
            <Button variant="ghost" className="h-11 rounded-full px-4" onClick={() => setDeleting(false)}>Keep it</Button>
            <Button className="h-11 rounded-full px-5" disabled={actions.remove.isPending} onClick={() => actions.remove.mutate(undefined, { onSuccess: () => router.push("/vault") })}>Delete recipe</Button>
          </div>
        </DialogContent>
      </Dialog>

      <EditDialog recipe={recipe} open={editing} onClose={() => setEditing(false)} />
      <AssistantSheet recipe={recipe} open={asking} onOpenChange={setAsking} onReplay={(s) => setReplay(segmentFor(s))} />
      <ReplayDialog recipe={recipe} segment={replay} onClose={() => setReplay(null)} />
    </main>
  );
}
