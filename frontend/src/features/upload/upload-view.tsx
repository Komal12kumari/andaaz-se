"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { AnimatePresence, motion } from "framer-motion";
import { Camera, CircleStop, FileVideo, Lock, Trash2, UploadCloud } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { type FileRejection, useDropzone } from "react-dropzone";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Button } from "@/components/ui/button";
import { useHealth, useStartJob } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import { recipes } from "@/services/recipes";
import { uploadVideo } from "@/services/uploads";
import { useQueryClient } from "@tanstack/react-query";
import { cn } from "@/lib/utils";

const MAX_BYTES = 500 * 1024 * 1024;

const languages = ["Hinglish", "Hindi", "English"];
const cuisines = ["North Indian", "Punjabi", "Rajasthani", "Bengali", "Gujarati", "Maharashtrian", "South Indian", "Kashmiri", "Other"];

const schema = z.object({
  name: z.string().trim().min(1, "What is this dish called?").max(120, "Keep it under 120 characters"),
  cook: z.string().trim().min(1, "Who is cooking?").max(120, "Keep it under 120 characters"),
  relation: z.string().trim().max(120, "Keep it under 120 characters"),
  language: z.string().min(1, "Choose the language they speak in the video"),
  cuisine: z.string().min(1, "Choose a regional cuisine"),
  story: z.string().max(3000, "Keep it under 3,000 characters"),
  consent: z.boolean().refine((v) => v, "Please confirm you have their permission"),
});
type FormValues = z.infer<typeof schema>;

type Video = { file: File; url: string; duration: number | null };

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function rejectionMessage(rejection: FileRejection) {
  const code = rejection.errors[0]?.code;
  if (code === "file-too-large") return "That video is over 500 MB. Try a shorter clip or a lower resolution.";
  if (code === "too-many-files") return "Choose one video at a time.";
  return "That file type isn’t supported. Choose an MP4, MOV or WebM video.";
}

function Recorder({ onRecorded, onCancel }: { onRecorded: (file: File, seconds: number) => void; onCancel: () => void }) {
  const preview = useRef<HTMLVideoElement>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const [state, setState] = useState<"starting" | "ready" | "recording" | "error">("starting");
  const [error, setError] = useState("");
  const [seconds, setSeconds] = useState(0);
  const started = useRef(0);

  useEffect(() => {
    let cancelled = false;
    async function open() {
      try {
        if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
          throw new Error("unsupported");
        }
        const s = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: true });
        if (cancelled) return s.getTracks().forEach((t) => t.stop());
        stream.current = s;
        if (preview.current) {
          preview.current.srcObject = s;
          void preview.current.play().catch(() => {});
        }
        setState("ready");
      } catch (e) {
        if (cancelled) return;
        const name = e instanceof Error ? e.name : "";
        setError(
          name === "NotAllowedError"
            ? "Camera or microphone access was blocked. Allow it in your browser settings, or upload a video instead."
            : name === "NotFoundError"
              ? "No camera or microphone was found on this device. You can upload a video instead."
              : "Recording isn’t available in this browser. You can upload a video instead.",
        );
        setState("error");
      }
    }
    void open();
    return () => {
      cancelled = true;
      if (recorder.current?.state === "recording") {
        recorder.current.onstop = null;
        recorder.current.stop();
      }
      stream.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  useEffect(() => {
    if (state !== "recording") return;
    const id = window.setInterval(() => setSeconds((Date.now() - started.current) / 1000), 250);
    return () => window.clearInterval(id);
  }, [state]);

  function start() {
    if (!stream.current) return;
    const mimeType = ["video/webm;codecs=vp9,opus", "video/webm", "video/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(stream.current, mimeType ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      const type = (rec.mimeType || "video/webm").split(";")[0];
      const file = new File(chunks, `recording.${type === "video/mp4" ? "mp4" : "webm"}`, { type });
      onRecorded(file, (Date.now() - started.current) / 1000);
    };
    recorder.current = rec;
    started.current = Date.now();
    rec.start();
    setSeconds(0);
    setState("recording");
  }

  if (state === "error") {
    return (
      <div className="grid min-h-72 place-items-center rounded-3xl border border-dashed bg-card p-8 text-center">
        <div>
          <Camera className="mx-auto size-10 text-terracotta" aria-hidden="true" />
          <p role="alert" className="mx-auto mt-4 max-w-sm text-sm text-charcoal">{error}</p>
          <Button variant="outline" className="mt-5 h-11 rounded-full px-5" onClick={onCancel}>Upload a video instead</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-3xl bg-charcoal">
      <div className="relative">
        <video ref={preview} muted playsInline className="aspect-video w-full bg-black object-cover" />
        {state === "recording" && (
          <span className="absolute left-3 top-3 flex items-center gap-2 rounded-full bg-black/70 px-3 py-1.5 text-xs text-white">
            <span className="size-2 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
            Recording <span className="tabular-nums">{formatTimestamp(seconds)}</span>
          </span>
        )}
      </div>
      <div className="flex flex-wrap justify-center gap-3 p-4">
        {state === "recording" ? (
          <Button className="h-12 rounded-full px-6" onClick={() => recorder.current?.stop()}>
            <CircleStop aria-hidden="true" /> Stop recording
          </Button>
        ) : (
          <>
            <Button className="h-12 rounded-full px-6" disabled={state !== "ready"} onClick={start}>
              <Camera aria-hidden="true" /> {state === "ready" ? "Start recording" : "Waiting for camera…"}
            </Button>
            <Button variant="outline" className="h-12 rounded-full bg-card px-5" onClick={onCancel}>Cancel</Button>
          </>
        )}
      </div>
    </div>
  );
}

const field = "mt-2 w-full rounded-xl border border-input bg-white px-4 text-base";

function FieldError({ message }: { message?: string }) {
  return message ? <span role="alert" className="mt-1.5 block text-xs font-normal text-destructive">{message}</span> : null;
}

export function UploadView() {
  const [video, setVideo] = useState<Video | null>(null);
  const [recording, setRecording] = useState(false);
  const [fileError, setFileError] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const controller = useRef<AbortController | null>(null);
  // Remembered across attempts, so retrying after a later failure doesn't upload the same video twice.
  const uploaded = useRef<{ file: File; id: string } | null>(null);
  const router = useRouter();
  const client = useQueryClient();
  const startJob = useStartJob();
  const { data: health } = useHealth();
  const ai = health?.ai_processing_available;
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", cook: "", relation: "", language: "", cuisine: "", story: "", consent: false },
  });

  useEffect(() => () => controller.current?.abort(), []);

  useEffect(() => {
    if (!video) return;
    const url = video.url;
    return () => URL.revokeObjectURL(url);
  }, [video?.url]); // eslint-disable-line react-hooks/exhaustive-deps

  const accept = useCallback((file: File, duration: number | null = null) => {
    setFileError(null);
    setRecording(false);
    setVideo({ file, url: URL.createObjectURL(file), duration });
  }, []);

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    accept: { "video/mp4": [".mp4"], "video/quicktime": [".mov"], "video/webm": [".webm"] },
    maxFiles: 1,
    maxSize: MAX_BYTES,
    onDrop: (accepted, rejected) => {
      if (accepted[0]) accept(accepted[0]);
      else if (rejected[0]) setFileError(rejectionMessage(rejected[0]));
    },
  });

  const onSubmit = (event: React.FormEvent) => void handleSubmit(
    async (values) => {
      if (!video) return setFileError("Add the cooking video first.");
      setSubmitError(null);
      try {
        if (uploaded.current?.file !== video.file) {
          controller.current = new AbortController();
          setProgress(0);
          const id = await uploadVideo(video.file, setProgress, controller.current.signal);
          uploaded.current = { file: video.file, id };
        }
        setProgress(1);
        const recipe = await recipes.create({
          upload_id: uploaded.current.id,
          title: values.name,
          cook_name: values.cook,
          cook_relation: values.relation,
          language: values.language,
          cuisine: values.cuisine,
          family_story: values.story,
          consent: true,
        });
        void client.invalidateQueries({ queryKey: ["recipes"] });
        const job = await startJob.mutateAsync(recipe.id);
        router.push(`/jobs/${job.id}`);
        // Stay in the busy state until the next page takes over.
        await new Promise(() => {});
      } catch (e) {
        setProgress(null);
        if (e instanceof DOMException && e.name === "AbortError") return;
        setSubmitError(e instanceof Error ? e.message : "Something went wrong. Please try again.");
      }
    },
    () => {
      if (!video) setFileError("Add the cooking video first.");
    },
  )(event);

  return (
    <main className="mx-auto max-w-6xl px-5 py-10 sm:py-14">
      <p className="text-xs font-medium uppercase tracking-[0.22em] text-terracotta-deep">Preserve a recipe</p>
      <h1 className="mt-4 text-4xl text-maroon sm:text-5xl">Start with them, cooking.</h1>
      <p className="mt-4 max-w-xl leading-relaxed text-muted-foreground">
        One video, as it happened. Keep their hands and the pan in frame, and let them talk.
      </p>

      <form noValidate onSubmit={onSubmit} className="mt-10 grid items-start gap-10 lg:grid-cols-[1.1fr_.9fr]">
        <div className="lg:sticky lg:top-24">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={video ? "preview" : recording ? "record" : "drop"} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
              {video ? (
                <div className="overflow-hidden rounded-3xl border bg-card" data-testid="video-preview">
                  <video src={video.url} controls playsInline className="aspect-video w-full bg-black"
                    onLoadedMetadata={(e) => {
                      const d = e.currentTarget.duration;
                      if (Number.isFinite(d)) setVideo((v) => (v ? { ...v, duration: d } : v));
                    }} />
                  <div className="flex items-center gap-3 p-4">
                    <FileVideo className="size-6 shrink-0 text-maroon" aria-hidden="true" />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm font-medium text-charcoal">{video.file.name}</p>
                      <p className="mt-0.5 text-xs text-muted-foreground">
                        <span data-testid="video-duration">{video.duration === null ? "Duration unavailable" : formatTimestamp(video.duration)}</span>
                        {" · "}
                        <span data-testid="video-size">{formatSize(video.file.size)}</span>
                      </p>
                    </div>
                    <Button type="button" variant="outline" className="h-11 rounded-full px-4" disabled={isSubmitting} onClick={() => setVideo(null)}>
                      <Trash2 aria-hidden="true" /> Remove
                    </Button>
                  </div>
                </div>
              ) : recording ? (
                <Recorder onRecorded={accept} onCancel={() => setRecording(false)} />
              ) : (
                <div>
                  <div {...getRootProps({ className: cn("grid min-h-72 cursor-pointer place-items-center rounded-3xl border-2 border-dashed p-8 text-center transition-colors", isDragActive ? "border-terracotta bg-terracotta/5" : "border-input bg-card hover:border-terracotta") })}>
                    <input {...getInputProps({ "aria-label": "Choose a cooking video" })} />
                    <div>
                      <span className="mx-auto grid size-20 place-items-center rounded-full bg-sand text-maroon">
                        <UploadCloud className="size-9" aria-hidden="true" />
                      </span>
                      <p className="mt-6 font-heading text-2xl text-charcoal">{isDragActive ? "Let go to add it" : "Drop the cooking video here"}</p>
                      <p className="mt-2 text-sm text-muted-foreground">or tap to choose a file · MP4, MOV or WebM, up to 500 MB</p>
                    </div>
                  </div>
                  <Button type="button" variant="outline" className="mt-3 h-12 w-full rounded-full bg-card" onClick={() => { setFileError(null); setRecording(true); }}>
                    <Camera aria-hidden="true" /> Record with this device’s camera
                  </Button>
                </div>
              )}
            </motion.div>
          </AnimatePresence>
          {fileError && !video && <p role="alert" className="mt-3 text-sm text-destructive">{fileError}</p>}
          <p className="mt-4 flex items-start gap-2 text-xs leading-relaxed text-muted-foreground">
            <Lock className="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
            {ai === undefined
              ? "Your video is stored privately on your Virasat server."
              : ai
                ? health?.mode === "free"
                  ? "Your video is stored on your Virasat server and its audio is transcribed there. To write the recipe, the transcript and selected frames are sent to Google Gemini."
                  : "Your video is stored on your Virasat server. To write the recipe, its audio is sent to Amazon Transcribe and selected frames to Amazon Bedrock."
                : "Your video is stored privately on your Virasat server. AI processing is switched off, so nothing is sent to AWS or any AI service."}
          </p>
        </div>

        <fieldset className="space-y-5 rounded-3xl border bg-card p-6 sm:p-8">
          <legend className="sr-only">About this recipe</legend>
          <label className="block text-sm font-medium">
            Recipe name
            <input {...register("name")} placeholder="Gajar ka halwa" className={cn(field, "h-12")} aria-invalid={!!errors.name} />
            <FieldError message={errors.name?.message} />
          </label>
          <label className="block text-sm font-medium">
            Cook’s name
            <input {...register("cook")} placeholder="Savitri Devi" className={cn(field, "h-12")} aria-invalid={!!errors.cook} />
            <FieldError message={errors.cook?.message} />
          </label>
          <label className="block text-sm font-medium">
            What do you call them? <span className="font-normal text-muted-foreground">(optional)</span>
            <input {...register("relation")} placeholder="Dadi, Nani, Ma" className={cn(field, "h-12")} />
            <FieldError message={errors.relation?.message} />
          </label>
          <div className="grid gap-5 sm:grid-cols-2">
            <label className="block text-sm font-medium">
              Language
              <select {...register("language")} className={cn(field, "h-12")} aria-invalid={!!errors.language}>
                <option value="">Choose</option>
                {languages.map((l) => <option key={l}>{l}</option>)}
              </select>
              <FieldError message={errors.language?.message} />
            </label>
            <label className="block text-sm font-medium">
              Regional cuisine
              <select {...register("cuisine")} className={cn(field, "h-12")} aria-invalid={!!errors.cuisine}>
                <option value="">Choose</option>
                {cuisines.map((c) => <option key={c}>{c}</option>)}
              </select>
              <FieldError message={errors.cuisine?.message} />
            </label>
          </div>
          <label className="block text-sm font-medium">
            Family story <span className="font-normal text-muted-foreground">(optional)</span>
            <textarea {...register("story")} rows={4} placeholder="When did they make this? Who was it for?" className={cn(field, "py-3")} />
            <FieldError message={errors.story?.message} />
          </label>
          <label className="flex items-start gap-3 rounded-2xl bg-sand p-4 text-sm leading-relaxed">
            <input type="checkbox" {...register("consent")} className="mt-0.5 size-5 shrink-0 accent-[#a84a2b]" />
            <span>
              Everyone who appears or speaks in this video has agreed to being recorded and to having it processed by AI.
              <FieldError message={errors.consent?.message} />
            </span>
          </label>
          {isSubmitting && progress !== null ? (
            <div data-testid="upload-progress" className="space-y-3 rounded-2xl bg-sand p-4">
              <div className="flex justify-between text-sm text-charcoal">
                <span role="status">{progress < 1 ? "Uploading your video…" : "Saving your recipe…"}</span>
                <span className="tabular-nums">{Math.round(progress * 100)}%</span>
              </div>
              <div role="progressbar" aria-label="Upload progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(progress * 100)} className="h-2 overflow-hidden rounded-full bg-white">
                <div className="h-full rounded-full bg-terracotta transition-[width]" style={{ width: `${progress * 100}%` }} />
              </div>
              {progress < 1 && (
                <Button type="button" variant="outline" className="h-11 w-full rounded-full bg-card" onClick={() => controller.current?.abort()}>Cancel upload</Button>
              )}
            </div>
          ) : (
            <Button type="submit" className="h-12 w-full rounded-full text-base" disabled={isSubmitting}>
              <UploadCloud aria-hidden="true" /> {submitError ? "Try again" : "Save and start processing"}
            </Button>
          )}
          {submitError && <p role="alert" className="text-sm text-destructive">{submitError}</p>}
          {ai !== undefined && (
            <p data-testid="processing-note" className="text-center text-xs text-muted-foreground">
              {ai ? "Videos up to a few minutes work best." : "This stores your video and extracts frames from it. AI processing is switched off on this server."}
            </p>
          )}
        </fieldset>
      </form>

    </main>
  );
}
