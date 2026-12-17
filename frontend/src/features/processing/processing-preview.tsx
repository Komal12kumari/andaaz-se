"use client";

import { AnimatePresence, motion } from "framer-motion";
import { AudioLines, BookOpenText, Check, CircleAlert, CloudUpload, Eye, GitMerge, Info, Play, RotateCcw, ShieldCheck, Sparkles, X, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Button, buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const stages: { title: string; detail: string; Icon: LucideIcon; tech: string }[] = [
  { title: "Uploading video", detail: "The recording goes to private storage.", Icon: CloudUpload, tech: "Amazon S3" },
  { title: "Listening to instructions", detail: "Speech becomes a transcript with a timestamp on every word.", Icon: AudioLines, tech: "Amazon Transcribe" },
  { title: "Identifying cooking actions", detail: "Scene changes are found and the useful frames are kept.", Icon: Eye, tech: "FFmpeg, OpenCV" },
  { title: "Matching speech with gestures", detail: "Each phrase is paired with what the hands were doing just before, during and after it.", Icon: GitMerge, tech: "Temporal alignment" },
  { title: "Understanding andaaz", detail: "Ambiguous amounts are interpreted only as far as the frames allow.", Icon: Sparkles, tech: "Amazon Bedrock" },
  { title: "Creating recipe", detail: "Steps, ingredients and checkpoints are assembled with their evidence.", Icon: BookOpenText, tech: "Strands Agents" },
  { title: "Validating instructions", detail: "Unsupported quantities and broken timestamps are caught before you see them.", Icon: ShieldCheck, tech: "Schema validation" },
];

const FAIL_AT = 3;
type Status = "idle" | "running" | "failed" | "done";

export function ProcessingPreview() {
  const [status, setStatus] = useState<Status>("idle");
  const [current, setCurrent] = useState(0);
  const [failNext, setFailNext] = useState(false);

  useEffect(() => {
    if (status !== "running") return;
    const id = window.setTimeout(() => {
      if (failNext && current === FAIL_AT) {
        setFailNext(false);
        setStatus("failed");
      } else if (current === stages.length - 1) {
        setStatus("done");
      } else {
        setCurrent(current + 1);
      }
    }, 900);
    return () => window.clearTimeout(id);
  }, [status, current, failNext]);

  function start() {
    setCurrent(0);
    setStatus("running");
  }

  const completed = status === "done" ? stages.length : status === "idle" ? 0 : current;
  const label = { idle: "Not started", running: "Walkthrough running", failed: "Walkthrough paused on an example error", done: "Walkthrough complete" }[status];

  return (
    <main className="mx-auto max-w-3xl px-5 py-10 sm:py-14">
      <div className="flex gap-3 rounded-2xl border border-turmeric/50 bg-[#fff8eb] p-4 text-sm leading-relaxed text-[#704709]">
        <Info className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
        <p><strong>Interface preview.</strong> No video is being uploaded or processed. This walks through the screen you’ll see once the pipeline is built, on a timer.</p>
      </div>

      <h1 className="mt-10 text-4xl text-maroon sm:text-5xl">How a recipe gets made</h1>
      <div className="mt-6 flex items-center justify-between text-sm">
        <p role="status" data-testid="job-status" className="text-charcoal">{label}</p>
        <p className="tabular-nums text-muted-foreground">{completed} of {stages.length} stages</p>
      </div>
      <div role="progressbar" aria-label="Walkthrough progress" aria-valuemin={0} aria-valuemax={stages.length} aria-valuenow={completed} className="mt-2 h-2 overflow-hidden rounded-full bg-sand">
        <motion.div className={cn("h-full rounded-full", status === "failed" ? "bg-destructive" : "bg-terracotta")} initial={false} animate={{ width: `${(completed / stages.length) * 100}%` }} />
      </div>

      <ol className="mt-8">
        {stages.map(({ title, detail, Icon, tech }, i) => {
          const done = i < completed;
          const active = i === current && (status === "running" || status === "failed");
          const failed = active && status === "failed";
          return (
            <li key={title} className="relative flex gap-4 pb-6 last:pb-0">
              {i < stages.length - 1 && <span aria-hidden="true" className={cn("absolute left-6 top-12 h-[calc(100%-3rem)] w-px", done ? "bg-olive" : "bg-border")} />}
              <span className={cn("relative grid size-12 shrink-0 place-items-center rounded-full border transition-colors duration-300",
                done ? "border-olive bg-olive text-white" : failed ? "border-destructive bg-destructive text-white" : active ? "border-terracotta bg-white text-terracotta-deep" : "bg-card text-muted-foreground")}>
                {done ? <Check className="size-5" aria-hidden="true" /> : failed ? <X className="size-5" aria-hidden="true" /> : <Icon className="size-5" aria-hidden="true" />}
                {active && !failed && (
                  <motion.span aria-hidden="true" className="absolute inset-0 rounded-full border-2 border-terracotta" animate={{ scale: [1, 1.25], opacity: [0.7, 0] }} transition={{ duration: 1.1, repeat: Infinity }} />
                )}
              </span>
              <div className={cn("flex-1 pt-1 transition-opacity", !done && !active && "opacity-70")}>
                <div className="flex flex-wrap items-baseline justify-between gap-x-3">
                  <h2 className="text-xl text-charcoal">{title}</h2>
                  <span className="text-[11px] uppercase tracking-wider text-muted-foreground">{tech}</span>
                </div>
                <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{detail}</p>
                <AnimatePresence>
                  {failed && (
                    <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: "auto" }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
                      <div role="alert" className="mt-3 rounded-2xl border border-destructive/30 bg-destructive/5 p-4">
                        <p className="flex gap-2 text-sm text-destructive"><CircleAlert className="size-5 shrink-0" aria-hidden="true" />Example error: this stage timed out. Completed stages are kept, so a retry resumes from here.</p>
                        <Button className="mt-3 h-11 rounded-full px-5" onClick={() => setStatus("running")}>
                          <RotateCcw aria-hidden="true" /> Retry this stage
                        </Button>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </div>
            </li>
          );
        })}
      </ol>

      <div className="mt-10 flex flex-col gap-3 rounded-3xl bg-sand p-6">
        {status === "done" ? (
          <>
            <p className="text-sm text-charcoal">That’s the whole journey. The sample below shows what comes out of it.</p>
            <Link href="/recipes/gajar-ka-halwa/understood" className={cn(buttonVariants(), "h-12 rounded-full")}>See what AI understood in the sample</Link>
            <Button variant="outline" className="h-12 rounded-full bg-card" onClick={start}><RotateCcw aria-hidden="true" /> Play it again</Button>
          </>
        ) : (
          <>
            <Button className="h-12 rounded-full" disabled={status !== "idle"} onClick={start}>
              <Play aria-hidden="true" /> Play the walkthrough
            </Button>
            <label className="flex min-h-11 items-center gap-3 text-sm text-charcoal">
              <input type="checkbox" className="size-5 accent-[#a84a2b]" checked={failNext} disabled={status === "failed"} onChange={(e) => setFailNext(e.target.checked)} />
              Include an example failure, to see error handling and retry
            </label>
          </>
        )}
      </div>
    </main>
  );
}
