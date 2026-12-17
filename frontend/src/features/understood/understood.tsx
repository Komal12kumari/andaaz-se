"use client";

import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowLeft, ArrowRight, Check, CheckCircle2, CircleHelp, Ear, Eye, EyeOff, FileText, Film,
  Pause, PencilLine, Play, ShieldCheck, Sparkles, Undo2, type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { ConfidenceBadge, DemoBadge } from "@/components/recipe/badges";
import { Frame } from "@/components/recipe/frame";
import { SaveError } from "@/components/recipe/query-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { useFrames, useRecipeActions, useVideoUrl } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Decision, Interpretation, SavedRecipe, VideoFrame } from "@/types/recipe";

type Mode = "words" | "video";

const decisionLabel: Record<Decision["status"], string> = {
  confirmed: "Confirmed by family",
  corrected: "Corrected by family",
  unknown: "Left to andaaz",
};

const stillLabels = ["Before", "As it’s said", "After"];

function Stage({ recipe, item }: { recipe: SavedRecipe; item: Interpretation }) {
  const demo = recipe.is_demo;
  const [time, setTime] = useState(item.timestamp);
  const [playing, setPlaying] = useState(false);
  const [unplayable, setUnplayable] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const { data: url } = useVideoUrl(recipe.id, !demo && recipe.has_video);
  const { data: frames } = useFrames(recipe.id, !demo);

  const span = item.window_end - item.window_start;
  const pct = (t: number) => Math.min(100, Math.max(0, ((t - item.window_start) / span) * 100));
  const byId = new Map<string, VideoFrame>(frames?.map((f) => [f.id, f]));
  const times = [item.window_start, item.timestamp, item.window_end];
  const nearest = item.evidence_frames.length === 3
    ? item.evidence_frames[time < (times[0] + times[1]) / 2 ? 0 : time < (times[1] + times[2]) / 2 ? 1 : 2]
    : item.evidence_frames[0];
  const canPlay = demo || (Boolean(url) && !unplayable);

  // Samples have no recording, so "playing" them is a clock. A real recording drives the time itself.
  useEffect(() => {
    if (!playing || !demo) return;
    const id = window.setInterval(() => setTime((t) => Math.min(t + 0.1, item.window_end)), 100);
    return () => window.clearInterval(id);
  }, [playing, demo, item.window_end]);

  if (demo && playing && time >= item.window_end) setPlaying(false);

  function seek(t: number) {
    video.current?.pause();
    if (video.current) video.current.currentTime = t;
    setPlaying(false);
    setTime(t);
  }

  function toggle() {
    let from = time;
    if (!playing && time >= item.window_end - 0.05) from = item.window_start;
    setTime(from);
    if (video.current) {
      if (playing) video.current.pause();
      else {
        video.current.currentTime = from;
        void video.current.play().catch(() => setPlaying(false));
      }
    }
    setPlaying(!playing);
  }

  const still = (index: number, className: string) => {
    if (demo) return <Frame art={recipe.art} time={times[index]} progress={pct(times[index]) / 100} label={false} className={className} />;
    const frame = byId.get(item.evidence_frames[index] ?? "");
    return frame ? (
      // eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, must not go through the image optimiser
      <img src={frame.url} alt="" data-testid="moment-frame" className={cn("aspect-video w-full bg-black object-contain", className)} />
    ) : (
      <span className={cn("grid aspect-video place-items-center bg-white/5", className)}><Film className="size-5 text-ivory/50" aria-hidden="true" /></span>
    );
  };

  const big = byId.get(nearest ?? "");

  return (
    <div className="grid gap-4 overflow-hidden rounded-3xl bg-charcoal p-3 text-ivory sm:p-4 lg:grid-cols-[1.55fr_1fr]">
      <div className="relative overflow-hidden rounded-2xl bg-black">
        {demo ? (
          <Frame art={recipe.art} time={time} progress={pct(time) / 100} label={false} className="aspect-video" />
        ) : url && !unplayable ? (
          <video ref={video} src={url} playsInline preload="metadata" data-testid="moment-video"
            className="aspect-video w-full bg-black object-contain"
            onLoadedMetadata={(e) => { e.currentTarget.currentTime = time; }}
            onError={() => setUnplayable(true)}
            onPause={() => setPlaying(false)}
            onTimeUpdate={(e) => {
              const t = e.currentTarget.currentTime;
              if (!e.currentTarget.paused && t >= item.window_end) e.currentTarget.pause();
              setTime(Math.min(Math.max(t, item.window_start), item.window_end));
            }} />
        ) : big ? (
          // eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, must not go through the image optimiser
          <img src={big.url} alt={`Frame from the video at ${formatTimestamp(big.t)}`} className="aspect-video w-full object-contain" />
        ) : (
          <div className="grid aspect-video place-items-center text-xs text-ivory/60">No picture available for this moment</div>
        )}
        <span className="pointer-events-none absolute left-3 top-3 rounded-full bg-black/65 px-2.5 py-1 text-[10px] font-medium">
          {demo ? "Illustrative frames" : unplayable ? "From your video · this browser can’t play it, showing stills" : "From your video"}
        </span>
      </div>

      <div className="flex flex-col justify-between gap-4">
        <div className="px-1 pt-1">
          <p className="text-[11px] uppercase tracking-[0.18em] text-ivory/60">The moment</p>
          <p className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <span lang={item.original_hindi ? "hi" : undefined} className="font-heading text-2xl text-turmeric sm:text-3xl">“{item.phrase || item.ingredient}”</span>
            <span className="text-sm tabular-nums text-ivory/70">said at {formatTimestamp(item.timestamp)}</span>
          </p>
        </div>

        <div className="grid grid-cols-3 gap-2">
          {times.map((t, i) => (
            <button key={i} type="button" onClick={() => seek(t)}
              className={cn("overflow-hidden rounded-xl text-left ring-2 transition", Math.abs(time - t) < 0.2 ? "ring-turmeric" : "ring-transparent hover:ring-ivory/30")}>
              {still(i, "")}
              <span className="block bg-white/5 px-2 py-1.5 text-[11px] leading-tight">
                {stillLabels[i]}
                <span className="block tabular-nums text-ivory/60">{formatTimestamp(t)}</span>
              </span>
            </button>
          ))}
        </div>

        <div className="flex items-center gap-3">
          <button type="button" disabled={!canPlay} aria-label={playing ? "Pause evidence window" : "Play evidence window"} onClick={toggle}
            className="grid size-11 shrink-0 place-items-center rounded-full bg-terracotta-deep text-white transition-transform active:scale-95 disabled:opacity-40">
            {playing ? <Pause className="size-5" aria-hidden="true" /> : <Play className="size-5" aria-hidden="true" />}
          </button>
          <div className="min-w-0 flex-1">
            <div className="relative">
              <input type="range" min={item.window_start} max={item.window_end} step={0.1} value={time}
                aria-label="Scrub through the evidence window" aria-valuetext={formatTimestamp(time)}
                onChange={(e) => seek(Number(e.target.value))}
                className="block h-8 w-full accent-[#e9a23b]" />
              <span aria-hidden="true" className="pointer-events-none absolute -top-0.5 h-2 w-0.5 rounded bg-terracotta"
                style={{ left: `calc(${pct(item.timestamp)}% + ${8 - pct(item.timestamp) * 0.16}px)` }} />
            </div>
            <div className="flex justify-between text-[11px] tabular-nums text-ivory/65">
              <span>{formatTimestamp(item.window_start)}</span>
              <span data-testid="evidence-time" className="text-ivory">{formatTimestamp(time)}</span>
              <span>{formatTimestamp(item.window_end)}</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

const units = ["spoons", "teaspoons", "tablespoons", "katori", "cups", "grams", "ml", "ladles", "handfuls", "pinches"];
const field = "h-11 w-full rounded-xl border border-input bg-white px-3 text-base text-charcoal";

function Editor({ item, busy, onSave, onCancel }: {
  item: Interpretation;
  busy: boolean;
  onSave: (value: string) => void;
  onCancel: () => void;
}) {
  const cue = item.kind === "cue";
  const [measured, setMeasured] = useState(!cue);
  const [amount, setAmount] = useState("");
  const [unit, setUnit] = useState(units[0]);
  const [words, setWords] = useState(item.estimated_quantity ?? "");
  const value = measured ? (amount.trim() ? `${amount.trim()} ${unit}` : "") : words.trim();

  return (
    <form className="mt-4" onSubmit={(e) => { e.preventDefault(); if (value) onSave(value); }}>
      {!cue && (
        <div role="group" aria-label="How do you want to give the amount?" className="grid grid-cols-2 gap-1 rounded-xl bg-sand p-1">
          {([[true, "Amount and unit"], [false, "In your words"]] as const).map(([option, label]) => (
            <button key={label} type="button" aria-pressed={measured === option} onClick={() => setMeasured(option)}
              className={cn("min-h-10 rounded-lg px-2 text-xs font-medium transition-colors", measured === option ? "bg-white text-maroon shadow-sm" : "text-charcoal")}>
              {label}
            </button>
          ))}
        </div>
      )}
      {measured ? (
        <div className="mt-3 space-y-2">
          <label className="block text-xs font-medium text-charcoal">
            Amount
            <input autoFocus inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} maxLength={20}
              placeholder="2" className={cn(field, "mt-1.5")} />
          </label>
          <label className="block text-xs font-medium text-charcoal">
            Unit
            <select value={unit} onChange={(e) => setUnit(e.target.value)} className={cn(field, "mt-1.5")}>
              {units.map((u) => <option key={u}>{u}</option>)}
            </select>
          </label>
        </div>
      ) : (
        <label className="mt-3 block text-xs font-medium text-charcoal">
          {cue ? "How does your family know it’s ready?" : "In your family’s words"}
          <textarea autoFocus value={words} onChange={(e) => setWords(e.target.value)} maxLength={120} rows={3}
            placeholder={cue ? "For example: when it smells nutty" : "For example: Dadi’s small spoon, heaped"}
            className={cn(field, "mt-1.5 h-auto py-2.5")} />
        </label>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <Button type="submit" className="h-11 rounded-full px-5" disabled={!value || busy}>Save</Button>
        <Button type="button" variant="ghost" className="h-11 rounded-full px-4" onClick={onCancel}>Cancel</Button>
      </div>
    </form>
  );
}

function Confirmation({ recipe, item, mode }: { recipe: SavedRecipe; item: Interpretation; mode: Mode }) {
  const decision = recipe.decisions[item.id];
  const { decide: mutation } = useRecipeActions(recipe.id);
  const busy = mutation.isPending;
  const [editing, setEditing] = useState(false);
  const cue = item.kind === "cue";

  if (decision) {
    return (
      <motion.div initial={{ opacity: 0, scale: 0.98 }} animate={{ opacity: 1, scale: 1 }}
        data-testid="decision" className="rounded-xl border border-olive/30 bg-olive/10 p-4">
        <p className="flex items-center gap-2 text-sm font-medium text-olive-deep">
          <CheckCircle2 className="size-5 shrink-0" aria-hidden="true" />
          {decisionLabel[decision.status]}
        </p>
        <p className="mt-2 font-heading text-xl text-charcoal">
          {decision.status === "unknown" ? (cue ? "No fixed cue. Cook it by feel." : "No fixed quantity. Cook it by feel.") : decision.value}
        </p>
        <Button variant="ghost" className="-ml-2 mt-2 h-10" disabled={busy} onClick={() => mutation.mutate({ interpretationId: item.id, decision: { status: null } }, { onSuccess: () => setEditing(false) })}>
          <Undo2 aria-hidden="true" /> Change this
        </Button>
        <SaveError error={mutation.error} className="mt-2" />
      </motion.div>
    );
  }

  const estimate = item.estimated_quantity;
  const question = mode === "words"
    ? "Everything. From the words alone, only your family could answer this."
    : item.question || (cue ? "What should it look like at this point?" : "How much does your family use here?");
  const action = "h-auto min-h-11 justify-start whitespace-normal rounded-xl px-3 py-2 text-left";

  return (
    <div>
      <p className="font-heading text-lg leading-snug text-charcoal">{question}</p>
      {editing ? (
        <Editor item={item} busy={busy} onCancel={() => setEditing(false)}
          onSave={(value) => mutation.mutate({ interpretationId: item.id, decision: { status: "corrected", value } })} />
      ) : (
        <div className="mt-4 grid gap-2">
          {estimate && mode === "video" && (
            <Button className={action} disabled={busy} onClick={() => mutation.mutate({ interpretationId: item.id, decision: { status: "confirmed" } })}>
              <Check aria-hidden="true" /> Yes, that’s right
            </Button>
          )}
          <Button variant="outline" className={cn(action, "bg-card")} onClick={() => setEditing(true)}>
            <PencilLine aria-hidden="true" /> {cue ? "Describe it myself" : "Enter the measurement"}
          </Button>
          <Button variant="outline" className={cn(action, "bg-card")} disabled={busy} onClick={() => mutation.mutate({ interpretationId: item.id, decision: { status: "unknown" } })}>
            <CircleHelp aria-hidden="true" /> Nobody knows. It’s andaaz
          </Button>
        </div>
      )}
      <SaveError error={mutation.error} className="mt-3" />
    </div>
  );
}

function Column({ n, title, Icon, tone, testid, children }: {
  n: number;
  title: string;
  Icon: LucideIcon;
  tone: string;
  testid: string;
  children: ReactNode;
}) {
  return (
    <motion.section data-testid={testid}
      initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: (n - 1) * 0.09, duration: 0.32 }}
      className={cn("flex min-w-0 flex-col rounded-2xl border p-5", tone)}>
      <h2 className="flex items-center gap-2.5 font-sans text-[11px] font-medium uppercase tracking-[0.14em] text-charcoal">
        <span className="grid size-7 shrink-0 place-items-center rounded-full bg-maroon text-[11px] tabular-nums text-white">{n}</span>
        <span className="flex-1">{title}</span>
        <Icon className="size-4 shrink-0 text-maroon" aria-hidden="true" />
      </h2>
      <div className="mt-4 flex-1">{children}</div>
    </motion.section>
  );
}

function Columns({ recipe, item, mode }: { recipe: SavedRecipe; item: Interpretation; mode: Mode }) {
  const who = recipe.cook.relation;
  const video = mode === "video";
  const hindi = item.original_hindi;
  const cue = item.kind === "cue";

  return (
    <div data-testid="understanding" className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
      <Column n={1} title={`What ${who} said`} Icon={Ear} tone="bg-sand" testid="col-said">
        {hindi && <p lang="hi" className="font-hindi text-xl leading-relaxed text-maroon">“{hindi}”</p>}
        <p className={cn("text-charcoal", hindi ? "mt-2 font-heading text-base italic" : "font-heading text-xl italic")}>{item.original_instruction}</p>
        {item.translation_en && <p className="mt-2 text-sm text-muted-foreground">{item.translation_en}</p>}
        <p className="mt-4 text-xs tabular-nums text-muted-foreground">At {formatTimestamp(item.timestamp)} in the video</p>
      </Column>

      <Column n={2} title={`What ${who} did`} Icon={video ? Eye : EyeOff} tone={video ? "bg-card" : "border-dashed bg-transparent"} testid="col-did">
        {!video ? (
          <p className="text-sm leading-relaxed text-muted-foreground">A transcript can’t see. Whatever {who}’s hands were doing is missing.</p>
        ) : item.evidence.length ? (
          <>
            <ul className="space-y-2.5">
              {item.evidence.map((e, i) => (
                <li key={i} className="flex gap-2.5 text-sm text-charcoal">
                  <Check className="mt-0.5 size-4 shrink-0 text-olive" aria-hidden="true" /> {e}
                </li>
              ))}
            </ul>
            <p className="mt-4 text-xs tabular-nums text-muted-foreground">Seen between {formatTimestamp(item.window_start)} and {formatTimestamp(item.window_end)}</p>
          </>
        ) : (
          <p className="text-sm leading-relaxed text-muted-foreground">Nothing in the frames for this moment could be tied to what was said.</p>
        )}
      </Column>

      <Column n={3} title="What AI understood" Icon={video ? Sparkles : FileText} tone="border-turmeric/50 bg-[#fff8eb]" testid="col-understood">
        <AnimatePresence mode="wait" initial={false}>
          <motion.div key={mode} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
            <p className="text-[11px] font-medium uppercase tracking-wider text-[#704709]">{video ? "From the words and the video" : "From the words only"}</p>
            {video ? (
              <>
                <p className={cn("mt-2 font-heading text-2xl leading-snug", item.estimated_quantity ? "text-charcoal" : "text-terracotta-deep")}>
                  {item.estimated_quantity ?? (cue ? "No clear cue in the video" : "No estimate given")}
                </p>
                <div className="mt-3"><ConfidenceBadge confidence={item.confidence} /></div>
                <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{item.reasoning_summary}</p>
              </>
            ) : (
              <>
                <p className="mt-2 font-heading text-2xl leading-snug text-terracotta-deep">{cue ? "“Like this.” Like what?" : "An unknown amount"}</p>
                <div className="mt-3"><ConfidenceBadge confidence="low" /></div>
                <p className="mt-3 text-sm leading-relaxed text-muted-foreground">
                  {item.transcript_only?.understanding ?? "No words-only reading was recorded for this moment."}
                </p>
              </>
            )}
          </motion.div>
        </AnimatePresence>
        <p className="mt-4 flex gap-2 rounded-xl bg-white/70 p-3 text-xs leading-relaxed text-charcoal" data-testid="measurement-guard">
          <ShieldCheck className="size-4 shrink-0 text-olive-deep" aria-hidden="true" />
          {item.measurement_withheld
            ? "The model suggested an amount or time that isn’t in the recording. It was removed."
            : cue ? "No time or temperature is shown unless it was said." : "No grams, spoons or cups are filled in unless they were said or can be counted on screen."}
        </p>
      </Column>

      <Column n={4} title="What needs confirmation" Icon={CircleHelp} tone="border-terracotta/40 bg-card" testid="col-confirm">
        <Confirmation recipe={recipe} item={item} mode={mode} />
      </Column>
    </div>
  );
}

function ModeSwitch({ mode, onChange }: { mode: Mode; onChange: (mode: Mode) => void }) {
  const options = [
    { value: "words", label: "Words only", hint: "What a transcript gives you", Icon: FileText },
    { value: "video", label: "Words + video", hint: "What Andaaz Se gives you", Icon: Film },
  ] as const;
  return (
    <div role="group" aria-label="Compare interpretations" className="grid grid-cols-2 gap-1 rounded-2xl bg-sand p-1.5 sm:max-w-xl">
      {options.map(({ value, label, hint, Icon }) => (
        <button key={value} type="button" aria-pressed={mode === value} onClick={() => onChange(value)}
          className="relative min-h-14 rounded-xl px-3 py-2 text-left">
          {mode === value && <motion.span layoutId="mode-pill" className="absolute inset-0 rounded-xl bg-maroon shadow-sm" transition={{ type: "spring", bounce: 0.15, duration: 0.45 }} />}
          <span className={cn("relative flex items-center gap-2.5", mode === value ? "text-white" : "text-charcoal")}>
            <Icon className="size-5 shrink-0" aria-hidden="true" />
            <span>
              <span className="block text-sm font-medium">{label}</span>
              <span className={cn("hidden text-[11px] sm:block", mode === value ? "text-white/75" : "text-muted-foreground")}>{hint}</span>
            </span>
          </span>
        </button>
      ))}
    </div>
  );
}

export function Understood({ recipe }: { recipe: SavedRecipe }) {
  const items = recipe.interpretations;
  const [index, setIndex] = useState(0);
  const [mode, setMode] = useState<Mode>("video");
  const decisions = recipe.decisions;
  const item = items[index];
  const done = items.filter((i) => decisions[i.id]).length;

  if (!item) {
    return (
      <main className="mx-auto max-w-xl px-5 py-24 text-center">
        <h1 className="text-4xl text-maroon">{recipe.is_demo ? "Nothing was ambiguous" : "No andaaz moments found"}</h1>
        <p className="mt-4 text-muted-foreground">
          {recipe.is_demo
            ? "Every instruction in this recipe was clear as spoken."
            : "We look for phrases like “thoda sa”, “itna”, “ek mutthi” and “jab aisa ho jaye”. None were found in this recipe’s transcript, or it was processed before this feature existed."}
        </p>
        <Link href={`/recipes/${recipe.id}`} className={cn(buttonVariants(), "mt-8 h-12 rounded-full px-6")}>Back to the recipe</Link>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-7xl px-5 py-8 sm:py-12">
      <Link href={`/recipes/${recipe.id}`} className="inline-flex min-h-11 items-center gap-2 text-sm text-terracotta-deep">
        <ArrowLeft className="size-4" aria-hidden="true" /> {recipe.title}
      </Link>
      <div className="mt-3 flex flex-col gap-5 md:flex-row md:items-end md:justify-between">
        <div>
          {recipe.is_demo ? <DemoBadge /> : (
            <span className="inline-flex rounded-full bg-sand px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-maroon">From your video</span>
          )}
          <h1 className="mt-4 text-4xl text-maroon sm:text-5xl">See what AI understood</h1>
          <p className="mt-3 max-w-2xl leading-relaxed text-muted-foreground">
            The Andaaz Engine finds the moments where {recipe.cook.relation} measured by feel, goes back to the video, and reads each one twice: once from the words alone, once with the frames. Switch between them to see what the video adds.
          </p>
        </div>
        <div className="shrink-0 md:w-52" data-testid="review-progress">
          <p className="text-sm text-charcoal"><span className="font-heading text-3xl text-maroon">{done}</span> of {items.length} reviewed</p>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-sand">
            <motion.div className="h-full rounded-full bg-olive" initial={false} animate={{ width: `${(done / items.length) * 100}%` }} />
          </div>
        </div>
      </div>

      <div role="group" aria-label="Ambiguous instructions" className="-mx-5 mt-8 flex gap-2 overflow-x-auto px-5 pb-2">
        {items.map((i, n) => (
          <button key={i.id} type="button" aria-pressed={n === index} onClick={() => setIndex(n)}
            className={cn("flex min-h-14 shrink-0 items-center gap-3 rounded-2xl border px-4 text-left transition-colors",
              n === index ? "border-maroon bg-maroon text-white" : "bg-card text-charcoal hover:border-terracotta")}>
            <span className={cn("grid size-7 place-items-center rounded-full text-xs",
              decisions[i.id] ? "bg-olive text-white" : n === index ? "bg-white/15" : "bg-sand")}>
              {decisions[i.id] ? <Check className="size-4" aria-label="Reviewed" /> : n + 1}
            </span>
            <span>
              <span className="block text-sm font-medium">{i.ingredient}</span>
              <span className={cn("block text-[11px] tabular-nums", n === index ? "text-white/70" : "text-muted-foreground")}>
                {i.phrase && i.phrase !== i.ingredient && <>“{i.phrase}” · </>}{formatTimestamp(i.timestamp)}
              </span>
            </span>
          </button>
        ))}
      </div>

      <div className="mt-5">
        <ModeSwitch mode={mode} onChange={setMode} />
      </div>

      <div key={item.id} className="mt-4">
        <Columns recipe={recipe} item={item} mode={mode} />
        <h2 className="mb-3 mt-8 text-2xl text-charcoal">The evidence</h2>
        <Stage recipe={recipe} item={item} />
      </div>

      <p className="mt-4 text-xs leading-relaxed text-muted-foreground">
        {recipe.is_demo
          ? "This sample has no recording: the frames are drawn and both readings are written by hand to show the feature. Upload a video to run it for real."
          : "The video and frames are from your recording. Both readings were written by an AI model from the same words; only the second was also shown the frames. It can be wrong, which is why nothing counts until your family confirms it."}
      </p>

      <div className="mt-4 flex justify-between">
        <Button variant="ghost" className="h-11 rounded-full" disabled={index === 0} onClick={() => setIndex(index - 1)}>
          <ArrowLeft aria-hidden="true" /> Previous
        </Button>
        {index < items.length - 1 ? (
          <Button variant="ghost" className="h-11 rounded-full" onClick={() => setIndex(index + 1)}>
            Next moment <ArrowRight aria-hidden="true" />
          </Button>
        ) : (
          <Link href={`/recipes/${recipe.id}`} className={cn(buttonVariants({ variant: "ghost" }), "h-11 rounded-full")}>
            See the recipe <ArrowRight aria-hidden="true" />
          </Link>
        )}
      </div>
    </main>
  );
}
