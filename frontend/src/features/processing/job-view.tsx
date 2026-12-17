"use client";

import { ArrowLeft, AudioLines, BookOpenText, Check, CircleAlert, CloudUpload, Eye, Film, GitMerge, Images, Loader2, RotateCcw, ShieldCheck, Sparkles, X, type LucideIcon, ScanSearch } from "lucide-react";
import Link from "next/link";
import { LoadError, Loading, SaveError } from "@/components/recipe/query-state";
import { Button, buttonVariants } from "@/components/ui/button";
import { useFrames, useHealth, useJob, useRetryJob } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Job, JobStatus, StageStatus } from "@/types/recipe";

export const jobStatusLabel: Record<JobStatus, string> = {
  queued: "Waiting to start",
  running: "Processing",
  succeeded: "Recipe ready",
  failed: "Stopped with an error",
  blocked: "Video processed up to the AI steps",
};

const local = "On your Virasat server";
// The stages that use a model, as they run with APP_MODE=free.
const freeWhere: Record<string, string> = {
  listen: "Whisper, on this computer",
  observe: "Strands agent with Google Gemini",
  generate: "Strands agent with Google Gemini",
  andaaz: "Strands agent with Google Gemini",
};

function Where({ stage, fallback }: { stage: string; fallback: string }) {
  const { data: health } = useHealth();
  const where = (health?.mode === "free" && freeWhere[stage]) || fallback;
  return where ? ` · ${where}` : null;
}

const stageInfo: Record<string, { title: string; Icon: LucideIcon; where: string }> = {
  upload: { title: "Storing and verifying the video", Icon: CloudUpload, where: local },
  prepare: { title: "Separating picture and sound", Icon: Film, where: `${local} · FFmpeg` },
  scenes: { title: "Finding scenes and key frames", Icon: Images, where: `${local} · PySceneDetect and OpenCV` },
  listen: { title: "Listening to instructions", Icon: AudioLines, where: "Amazon Transcribe" },
  align: { title: "Matching speech to what’s on screen", Icon: GitMerge, where: local },
  observe: { title: "Looking at what the hands do", Icon: Eye, where: "Amazon Bedrock" },
  generate: { title: "Writing the recipe", Icon: BookOpenText, where: "Strands agent on Amazon Bedrock" },
  andaaz: { title: "Going back to every “thoda sa” and “itna”", Icon: ScanSearch, where: "Strands agent on Amazon Bedrock" },
  validate: { title: "Checking every claim against the recording", Icon: ShieldCheck, where: local },
};

const stageLabel: Record<StageStatus, string> = {
  pending: "Not started",
  running: "In progress",
  done: "Done",
  failed: "Failed",
  unavailable: "Waiting for AI processing",
};

function ExtractedFrames({ job }: { job: Job }) {
  // Refetch as stages finish, because scene detection and alignment each add frames.
  const done = job.stages.filter((s) => s.status === "done").length;
  const { data } = useFrames(job.recipe_id, job.stages.some((s) => s.key === "scenes" && s.status === "done"), done);
  if (!data?.length) return null;
  return (
    <section aria-labelledby="frames-heading" className="mt-10">
      <h2 id="frames-heading" className="text-2xl text-charcoal">Frames from your video</h2>
      <p className="mt-1 text-sm text-muted-foreground">Taken at scene changes and, once the speech is known, at the moments things were said. Near-identical frames are kept once.</p>
      <ul className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4" data-testid="extracted-frames">
        {data.map((frame) => (
          <li key={frame.id} className="relative overflow-hidden rounded-xl bg-charcoal">
            {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, must not go through the image optimiser */}
            <img src={frame.url} alt={`Frame at ${formatTimestamp(frame.t)}`} loading="lazy" className="aspect-video w-full object-contain" />
            <span className="absolute bottom-1.5 left-1.5 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-medium tabular-nums text-white">{formatTimestamp(frame.t)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Blocked({ job, onContinue, busy }: { job: Job; onContinue: () => void; busy: boolean }) {
  const { data: health } = useHealth();
  return (
    <div className="mt-6 rounded-2xl bg-sand p-5">
      {health?.ai_processing_available ? (
        <p className="text-sm leading-relaxed text-charcoal">
          This video has only been processed on your Virasat server so far. {health.mode === "free" ? "Continuing transcribes its audio on this computer and sends the transcript and selected frames to Google Gemini." : "Continuing sends its audio to Amazon Transcribe and selected frames to Amazon Bedrock, in the AWS account this server is configured with."}
        </p>
      ) : (
        <p className="text-sm leading-relaxed text-charcoal">
          Your video is stored and its frames are extracted. AI processing is switched off on this server, so nothing has been transcribed or sent anywhere.
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        {health?.ai_processing_available && (
          <Button className="h-11 rounded-full px-5" disabled={busy} onClick={onContinue}>
            <Sparkles aria-hidden="true" /> Continue with AI processing
          </Button>
        )}
        <Link href={`/recipes/${job.recipe_id}`} className={cn(buttonVariants({ variant: health?.ai_processing_available ? "outline" : "default" }), "h-11 rounded-full px-5")}>Watch the saved video</Link>
      </div>
    </div>
  );
}

export function JobView({ id }: { id: string }) {
  const { data: job, error, refetch } = useJob(id);
  const retry = useRetryJob(id);

  if (!job) return error ? <LoadError error={error} onRetry={() => void refetch()} /> : <Loading label="Checking on your video…" />;

  const done = job.stages.filter((s) => s.status === "done").length;
  return (
    <main className="mx-auto max-w-3xl px-5 py-8 sm:py-12">
      <Link href={`/recipes/${job.recipe_id}`} className="inline-flex min-h-11 items-center gap-2 text-sm text-terracotta-deep">
        <ArrowLeft className="size-4" aria-hidden="true" /> {job.recipe_title}
      </Link>
      <h1 className="mt-3 text-4xl text-maroon sm:text-5xl">{job.recipe_title}</h1>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-2 text-sm">
        <p role="status" data-testid="job-status" className="text-charcoal">{jobStatusLabel[job.status]}</p>
        <p className="tabular-nums text-muted-foreground">{done} of {job.stages.length} stages complete</p>
      </div>
      <div role="progressbar" aria-label="Processing progress" aria-valuemin={0} aria-valuemax={job.stages.length} aria-valuenow={done} className="mt-2 h-2 overflow-hidden rounded-full bg-sand">
        <div className="h-full rounded-full bg-olive transition-[width] duration-500" style={{ width: `${(done / job.stages.length) * 100}%` }} />
      </div>

      {job.status === "failed" && job.error && (
        <div role="alert" className="mt-6 rounded-2xl border border-destructive/30 bg-destructive/5 p-5">
          <p className="flex gap-2 text-sm text-destructive"><CircleAlert className="size-5 shrink-0" aria-hidden="true" />{job.error.message}</p>
          <Button className="mt-4 h-11 rounded-full px-5" disabled={retry.isPending} onClick={() => retry.mutate()}>
            <RotateCcw aria-hidden="true" /> Retry
          </Button>
        </div>
      )}
      {job.status === "blocked" && <Blocked job={job} busy={retry.isPending} onContinue={() => retry.mutate()} />}
      {job.status === "succeeded" && (
        <Link href={`/recipes/${job.recipe_id}`} className={cn(buttonVariants(), "mt-6 h-12 rounded-full px-6")}>Open the recipe</Link>
      )}
      <SaveError error={retry.error} className="mt-4" />
      {error && <p role="alert" className="mt-4 text-sm text-destructive">Lost contact with the server. {error.message}</p>}

      <ol className="mt-8 divide-y rounded-2xl border bg-card">
        {job.stages.map((stage) => {
          const info = stageInfo[stage.key] ?? { title: stage.key, Icon: Sparkles, where: "" };
          const Icon = stage.status === "done" ? Check : stage.status === "failed" ? X : stage.status === "running" ? Loader2 : info.Icon;
          return (
            <li key={stage.key} data-testid={`stage-${stage.key}`} className="flex items-center gap-4 px-5 py-4">
              <span className={cn("grid size-11 shrink-0 place-items-center rounded-full",
                stage.status === "done" ? "bg-olive text-white" : stage.status === "failed" ? "bg-destructive text-white" : "bg-sand text-maroon")}>
                <Icon className={cn("size-5", stage.status === "running" && "animate-spin")} aria-hidden="true" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block font-heading text-lg text-charcoal">{info.title}</span>
                <span className="block text-xs text-muted-foreground">
                  {stageLabel[stage.status]}
                  <Where stage={stage.key} fallback={info.where} />
                </span>
              </span>
            </li>
          );
        })}
      </ol>

      <ExtractedFrames job={job} />
    </main>
  );
}
