"use client";

import { AnimatePresence, motion } from "framer-motion";
import { ArrowLeft, ArrowRight, Camera, Check, ChefHat, ListChecks, MessageCircle, Pause, Play, RotateCcw, TimerIcon, Volume2, VolumeX, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { RecipeFrame } from "@/components/recipe/recipe-frame";
import { Button, buttonVariants } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { SaveError } from "@/components/recipe/query-state";
import { AssistantSheet } from "@/features/assistant/assistant";
import { PhotoCompare } from "@/features/cooking/photo-compare";
import { useRecipeActions } from "@/hooks/use-recipes";
import { ReplayDialog } from "@/features/recipe/replay-dialog";
import type { Segment } from "@/features/recipe/player";
import { formatTimestamp } from "@/lib/format";
import { resolveIngredients } from "@/lib/recipe-view";
import { cn } from "@/lib/utils";
import type { SavedRecipe, Step } from "@/types/recipe";

/** `endsAt` is set while running; `left` (ms) is authoritative while paused. */
type TimerState = { left: number; endsAt: number | null };

function useNow(active: boolean) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!active) return;
    const id = window.setInterval(() => setNow(Date.now()), 250);
    return () => window.clearInterval(id);
  }, [active]);
  return now;
}

function StepTimer({ minutes, state, onChange }: { minutes: number; state: TimerState | undefined; onChange: (s: TimerState | null) => void }) {
  const running = state?.endsAt != null;
  const now = useNow(running);
  const total = minutes * 60_000;
  const left = !state ? total : state.endsAt != null ? Math.min(state.left, Math.max(0, state.endsAt - now)) : state.left;
  const finished = state !== undefined && left <= 0;

  return (
    <div data-testid="step-timer" className={cn("flex items-center gap-4 rounded-2xl border p-4", finished ? "border-olive bg-olive/10" : "bg-card")}>
      <TimerIcon className="size-6 shrink-0 text-terracotta-deep" aria-hidden="true" />
      <div className="flex-1">
        <p className="font-heading text-3xl tabular-nums text-charcoal" role="timer">{formatTimestamp(Math.ceil(left / 1000))}</p>
        <p className="text-xs text-muted-foreground" aria-live="polite">{finished ? "Time’s up. Check the pan." : `Suggested: ${minutes} min`}</p>
      </div>
      {!finished && (
        <Button size="icon-lg" className="size-12 rounded-full" aria-label={running ? "Pause timer" : "Start timer"}
          onClick={() => {
            const t = Date.now();
            onChange(running ? { left, endsAt: null } : { left, endsAt: t + left });
          }}>
          {running ? <Pause aria-hidden="true" /> : <Play aria-hidden="true" />}
        </Button>
      )}
      <Button variant="outline" size="icon-lg" className="size-12 rounded-full" aria-label="Reset timer" disabled={!state} onClick={() => onChange(null)}>
        <RotateCcw aria-hidden="true" />
      </Button>
    </div>
  );
}

function StepMoments({ recipe, step }: { recipe: SavedRecipe; step: Step }) {
  const items = recipe.interpretations.filter((i) => i.step_order === step.order);
  if (!items.length) return null;
  return (
    <ul className="space-y-2" data-testid="step-moments">
      {items.map((item) => {
        const decision = recipe.decisions[item.id];
        const answer = decision
          ? decision.status === "unknown" ? "No fixed answer. Cook it by feel." : decision.value
          : item.estimated_quantity ?? "The video doesn’t settle this.";
        return (
          <li key={item.id} className={cn("rounded-2xl border p-4", decision ? "border-olive/30 bg-olive/10" : "border-turmeric/50 bg-[#fff8eb]")}>
            <p className="text-sm text-muted-foreground">
              When {recipe.cook.relation} says <span className="font-medium text-maroon">“{item.phrase || item.ingredient}”</span>
            </p>
            <p className="mt-1 font-heading text-xl text-charcoal">{answer}</p>
            <p className="mt-1 text-xs text-muted-foreground">
              {decision ? "From your family" : item.estimated_quantity ? "AI’s reading of the video. Nobody has confirmed it yet." : "Nobody has answered this yet."}
            </p>
          </li>
        );
      })}
    </ul>
  );
}

/** Keeps a phone from dimming while someone cooks from it, where the browser allows. */
function useWakeLock(active: boolean) {
  useEffect(() => {
    if (!active || !("wakeLock" in navigator)) return;
    let lock: WakeLockSentinel | null = null;
    let done = false;
    const acquire = () => {
      if (document.visibilityState !== "visible") return;
      navigator.wakeLock.request("screen").then((l) => {
        if (done) void l.release();
        else lock = l;
      }, () => {});
    };
    acquire();
    document.addEventListener("visibilitychange", acquire);
    return () => {
      done = true;
      document.removeEventListener("visibilitychange", acquire);
      void lock?.release();
    };
  }, [active]);
}

const noSubscribe = () => () => {};

export function CookingMode({ recipe }: { recipe: SavedRecipe }) {
  const id = recipe.id;
  const { check, cookingStep } = useRecipeActions(id);
  const checked = recipe.checked;
  const steps = recipe.steps;

  const [index, setIndex] = useState(() => Math.min(Math.max((recipe.cooking_step ?? 1) - 1, 0), steps.length - 1));
  const [resumed, setResumed] = useState(() => (recipe.cooking_step ?? 1) > 1);
  const [finished, setFinished] = useState(false);
  const [timers, setTimers] = useState<Record<number, TimerState>>({});
  const [voice, setVoice] = useState(false);
  const [panel, setPanel] = useState<"ingredients" | "photo" | "assistant" | null>(null);
  const [replay, setReplay] = useState<Segment | null>(null);
  const nonce = useRef(0);
  const canSpeak = useSyncExternalStore(noSubscribe, () => "speechSynthesis" in window, () => true);

  const step = steps[index];
  const modal = panel !== null || replay !== null;
  useWakeLock(!finished);

  const saveStep = cookingStep.mutate;
  const saved = useRef(index);
  useEffect(() => {
    if (saved.current === index) return;
    saved.current = index;
    saveStep(index === 0 ? null : index + 1);
  }, [index, saveStep]);

  useEffect(() => {
    if (!voice || finished || !("speechSynthesis" in window)) return;
    const utterance = new SpeechSynthesisUtterance(`Step ${step.order}. ${step.instruction}`);
    utterance.lang = "en-IN";
    window.speechSynthesis.speak(utterance);
    return () => window.speechSynthesis.cancel();
  }, [voice, finished, step]);

  useEffect(() => {
    if (modal || finished) return;
    function onKey(e: KeyboardEvent) {
      if ((e.target as HTMLElement).closest("input, textarea, select")) return;
      if (e.key === "ArrowRight") setIndex((i) => Math.min(i + 1, steps.length - 1));
      if (e.key === "ArrowLeft") setIndex((i) => Math.max(i - 1, 0));
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [modal, finished, steps.length]);

  const replayStep = (s: Step) => {
    setPanel(null);
    setReplay({ start: s.start_s, end: s.end_s, nonce: ++nonce.current });
  };

  if (finished) {
    return (
      <main className="grid min-h-dvh place-items-center px-6 text-center">
        <motion.div initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} className="max-w-md">
          <span className="mx-auto grid size-24 place-items-center rounded-full bg-maroon text-turmeric"><ChefHat className="size-12" aria-hidden="true" /></span>
          <h1 className="mt-8 text-5xl text-maroon">Ban gaya.</h1>
          <p className="mt-5 text-lg leading-relaxed text-muted-foreground">
            You’ve made {recipe.title} the way {recipe.cook.relation} does. Take the first bowl to someone who’ll know if it’s right.
          </p>
          <div className="mt-9 flex flex-col gap-3">
            <Link href={`/recipes/${id}`} className={cn(buttonVariants(), "h-12 rounded-full")}>Back to the recipe</Link>
            <Button variant="outline" className="h-12 rounded-full bg-card" onClick={() => { setTimers({}); setIndex(0); setResumed(false); setFinished(false); }}>Cook it again</Button>
          </div>
        </motion.div>
      </main>
    );
  }

  const tool = "flex min-h-14 flex-1 flex-col items-center justify-center gap-1 rounded-2xl text-[11px] text-charcoal transition-colors hover:bg-sand disabled:opacity-40";

  return (
    <div className="flex min-h-dvh flex-col bg-ivory">
      <header className="flex items-center gap-3 px-4 py-3">
        <Link href={`/recipes/${id}`} aria-label="Exit cooking mode" className="grid size-12 place-items-center rounded-full border bg-card">
          <X aria-hidden="true" />
        </Link>
        <div className="min-w-0 flex-1 text-center">
          <p className="truncate font-heading text-lg text-maroon">{recipe.title}</p>
          <p className="text-xs text-muted-foreground" data-testid="step-count">Step {index + 1} of {steps.length}</p>
        </div>
        <span className="size-12" aria-hidden="true" />
      </header>
      <div role="progressbar" aria-label="Cooking progress" aria-valuemin={1} aria-valuemax={steps.length} aria-valuenow={index + 1} className="flex gap-1.5 px-4">
        {steps.map((s, i) => (
          <span key={s.order} className={cn("h-1.5 flex-1 rounded-full transition-colors duration-300", i <= index ? "bg-terracotta" : "bg-sand")} />
        ))}
      </div>

      <main className="mx-auto w-full max-w-6xl flex-1 px-5 py-6 lg:py-10">
        {resumed && (
          <div role="status" className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-sand px-5 py-2 text-sm text-charcoal">
            <span>You were partway through, so we’ve opened where you left off.</span>
            <Button variant="ghost" className="h-11 text-terracotta-deep" onClick={() => { setIndex(0); setResumed(false); }}>
              <RotateCcw aria-hidden="true" /> Start from step 1
            </Button>
          </div>
        )}
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={step.order} initial={{ opacity: 0, x: 16 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -16 }} transition={{ duration: 0.22 }}
            className="grid items-center gap-7 lg:grid-cols-2 lg:gap-14">
            <div>
              <RecipeFrame recipe={recipe} time={step.start_s} progress={step.order / steps.length} className="rounded-3xl max-lg:aspect-[16/9]" />
              {step.checkpoint && (
                <p className="mt-4 rounded-2xl bg-sand px-5 py-4 text-base text-charcoal"><span className="font-medium">Look for: </span>{step.checkpoint}</p>
              )}
            </div>
            <div className="space-y-6">
              <h1 data-testid="step-instruction" className="text-3xl leading-snug text-charcoal sm:text-4xl">{step.instruction}</h1>
              <figure className="border-l-2 border-turmeric pl-5">
                <blockquote>
                  {step.spoken.hindi ? (
                    <p lang="hi" className="font-hindi text-xl leading-relaxed text-maroon sm:text-2xl">“{step.spoken.hindi}”</p>
                  ) : (
                    <p className="text-xl leading-relaxed text-maroon">“{step.spoken.hinglish}”</p>
                  )}
                  <p className="mt-2 text-muted-foreground">{step.spoken.english}</p>
                </blockquote>
                <figcaption>
                  <Button variant="ghost" className="-ml-2 mt-2 h-11 text-terracotta-deep" onClick={() => replayStep(step)}>
                    <Play aria-hidden="true" /> Replay the original instruction
                  </Button>
                </figcaption>
              </figure>
              <StepMoments recipe={recipe} step={step} />
              {step.tip && <p className="text-base text-muted-foreground"><span className="font-medium text-charcoal">Tip: </span>{step.tip}</p>}
              {step.timer_minutes != null && (
                <StepTimer key={step.order} minutes={step.timer_minutes} state={timers[step.order]}
                  onChange={(next) => setTimers((all) => {
                    const copy = { ...all };
                    if (next) copy[step.order] = next;
                    else delete copy[step.order];
                    return copy;
                  })} />
              )}
            </div>
          </motion.div>
        </AnimatePresence>
      </main>

      <footer className="sticky bottom-0 border-t bg-white px-4 pb-[max(.75rem,env(safe-area-inset-bottom))] pt-2">
        <div className="mx-auto max-w-2xl">
          <div className="flex gap-1">
            <button type="button" className={tool} onClick={() => setPanel("ingredients")}><ListChecks className="size-6" aria-hidden="true" />Ingredients</button>
            <button type="button" className={tool} onClick={() => setPanel("photo")}><Camera className="size-6" aria-hidden="true" />Check my pan</button>
            <button type="button" className={tool} onClick={() => setPanel("assistant")}><MessageCircle className="size-6" aria-hidden="true" />Ask</button>
            <button type="button" className={tool} disabled={!canSpeak} aria-pressed={voice} onClick={() => setVoice(!voice)}>
              {voice ? <Volume2 className="size-6 text-terracotta-deep" aria-hidden="true" /> : <VolumeX className="size-6" aria-hidden="true" />}
              {!canSpeak ? "Voice unavailable" : voice ? "Voice on" : "Voice off"}
            </button>
          </div>
          <div className="mt-2 flex gap-3">
            <Button variant="outline" className="h-14 flex-1 rounded-full bg-card text-base" disabled={index === 0} onClick={() => setIndex(index - 1)}>
              <ArrowLeft aria-hidden="true" /> Previous
            </Button>
            {index < steps.length - 1 ? (
              <Button className="h-14 flex-[1.4] rounded-full text-base" onClick={() => setIndex(index + 1)}>
                Next step <ArrowRight aria-hidden="true" />
              </Button>
            ) : (
              <Button className="h-14 flex-[1.4] rounded-full text-base" onClick={() => { saveStep(null); setResumed(false); setFinished(true); }}>
                <Check aria-hidden="true" /> Finish
              </Button>
            )}
          </div>
        </div>
      </footer>

      <Dialog open={panel === "ingredients"} onOpenChange={(o) => !o && setPanel(null)}>
        <DialogContent className="max-h-[88dvh] overflow-y-auto p-6 sm:max-w-md">
          <DialogTitle className="text-2xl text-maroon">Ingredients</DialogTitle>
          <DialogDescription>Tick things off as you go.</DialogDescription>
          <ul className="divide-y">
            {resolveIngredients(recipe).map((i) => (
              <li key={i.name}>
                <label className="flex min-h-14 cursor-pointer items-center gap-4 py-2">
                  <input type="checkbox" className="size-6 accent-[#66785f]" checked={checked.includes(i.name)} onChange={() => check.mutate({ ingredient: i.name, checked: !checked.includes(i.name) })} />
                  <span>
                    <span className="block text-base font-medium text-charcoal">{i.name}</span>
                    <span className="block text-sm text-muted-foreground">
                      {i.family ? `${i.family.value} (your family)` : i.quantity === null ? "Quantity unknown" : i.requires_confirmation ? `${i.quantity} (unconfirmed)` : i.quantity}
                    </span>
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <SaveError error={check.error} />
        </DialogContent>
      </Dialog>
      <PhotoCompare recipe={recipe} step={step} open={panel === "photo"} onClose={() => setPanel(null)} />
      <AssistantSheet recipe={recipe} open={panel === "assistant"} onOpenChange={(o) => setPanel(o ? "assistant" : null)} onReplay={replayStep} />
      <ReplayDialog recipe={recipe} segment={replay} onClose={() => setReplay(null)} />
    </div>
  );
}
