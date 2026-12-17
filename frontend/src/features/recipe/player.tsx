"use client";

import { Film, Pause, Play, RotateCcw, Upload, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Frame } from "@/components/recipe/frame";
import { Button } from "@/components/ui/button";
import { useVideoUrl } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import type { Recipe, Step } from "@/types/recipe";

/** A request to play a part of the recipe. A new `nonce` replays the same segment. */
export type Segment = { start: number; end: number; nonce: number };

const STORYBOARD_SPEED = 8;

function stepAt(steps: Step[], time: number) {
  return steps.findLast((s) => s.start_s <= time) ?? steps[0];
}

export function Player({ recipe, segment, allowAttach = true }: {
  recipe: Recipe;
  segment: Segment | null;
  allowAttach?: boolean;
}) {
  const first = recipe.steps[0].start_s;
  const last = recipe.steps[recipe.steps.length - 1].end_s;
  const [time, setTime] = useState(segment?.start ?? first);
  const [playing, setPlaying] = useState(segment !== null);
  const [stopAt, setStopAt] = useState(segment?.end ?? last);
  const [seen, setSeen] = useState(segment?.nonce);
  const [attached, setVideo] = useState<{ url: string; name: string } | null>(null);
  const stored = useVideoUrl(recipe.id, !recipe.is_demo);
  const storedUrl = stored.data;
  const video = attached ?? (storedUrl ? { url: storedUrl, name: null } : null);
  const videoUrl = video?.url;
  const [notice, setNotice] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  if (segment && segment.nonce !== seen) {
    setSeen(segment.nonce);
    setTime(segment.start);
    setStopAt(segment.end);
    setPlaying(true);
    setNotice(null);
  }

  // Storyboard clock, used only while no real video is attached.
  useEffect(() => {
    if (!playing || videoUrl) return;
    const id = window.setInterval(() => {
      setTime((t) => Math.min(t + STORYBOARD_SPEED / 10, stopAt));
    }, 100);
    return () => window.clearInterval(id);
  }, [playing, videoUrl, stopAt]);

  if (playing && !video && time >= stopAt) setPlaying(false);

  useEffect(() => {
    const el = videoRef.current;
    if (!el || !videoUrl || !segment) return;
    const go = () => {
      if (segment.start >= el.duration) {
        setNotice(`This video is shorter than ${formatTimestamp(segment.start)}, so that moment isn’t in it.`);
        return;
      }
      el.currentTime = segment.start;
      void el.play().catch(() => setNotice("Press play to watch this part."));
    };
    if (el.readyState >= 1) go();
    else {
      el.addEventListener("loadedmetadata", go, { once: true });
      return () => el.removeEventListener("loadedmetadata", go);
    }
  }, [segment, videoUrl]);

  useEffect(() => {
    if (!attached) return;
    return () => URL.revokeObjectURL(attached.url);
  }, [attached]);

  const step = stepAt(recipe.steps, time);
  const progress = (time - step.start_s) / (step.end_s - step.start_s);

  if (!recipe.is_demo && !video) {
    return (
      <div data-testid="player" className="grid aspect-video place-items-center rounded-2xl border bg-sand px-5 text-center text-sm text-muted-foreground">
        {stored.error ? (
          <div>
            <p role="alert">{stored.error.message}</p>
            <Button variant="outline" className="mt-3 h-11 rounded-full px-5" onClick={() => void stored.refetch()}>Try again</Button>
          </div>
        ) : (
          "Loading video…"
        )}
      </div>
    );
  }

  function toggle() {
    if (playing) return setPlaying(false);
    if (time >= stopAt) {
      setStopAt(last);
      if (time >= last) setTime(first);
    }
    setPlaying(true);
  }

  return (
    <div data-testid="player" className="overflow-hidden rounded-2xl border bg-card">
      {video ? (
        <video ref={videoRef} src={video.url} controls playsInline className="aspect-video w-full bg-black"
          onTimeUpdate={(e) => {
            const el = e.currentTarget;
            if (segment && el.currentTime >= segment.end && el.currentTime < segment.end + 0.5) el.pause();
          }}
          onError={() => setNotice("This browser can’t play that file. Try an MP4 or WebM.")} />
      ) : (
        <div className="relative">
          <Frame art={recipe.art} time={time} progress={progress} />
          <p className="absolute inset-x-3 top-3 rounded-xl bg-black/60 px-3 py-2 text-center text-sm text-white">
            {step.spoken.hinglish}
          </p>
        </div>
      )}

      <div className="space-y-3 p-4">
        {!video && (
          <>
            <div className="flex items-center gap-3">
              <Button size="icon-lg" className="size-11 shrink-0 rounded-full" onClick={toggle} aria-label={playing ? "Pause storyboard" : "Play storyboard"}>
                {playing ? <Pause aria-hidden="true" /> : time >= last ? <RotateCcw aria-hidden="true" /> : <Play aria-hidden="true" />}
              </Button>
              <input type="range" min={first} max={last} step={1} value={time} aria-label="Storyboard position"
                aria-valuetext={formatTimestamp(time)}
                onChange={(e) => { setTime(Number(e.target.value)); setStopAt(last); }}
                className="min-w-0 flex-1 accent-[#a84a2b]" />
              <span data-testid="player-time" className="w-12 text-right text-xs tabular-nums text-muted-foreground">
                {formatTimestamp(time)}
              </span>
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">
              <Film className="mr-1.5 inline size-3.5" aria-hidden="true" />
              Illustrated storyboard at {STORYBOARD_SPEED}× speed. This sample has no recording.
            </p>
          </>
        )}
        {notice && <p role="status" className="text-xs text-maroon">{notice}</p>}
        {allowAttach && recipe.is_demo && (
          <div className="flex flex-wrap items-center gap-2">
            <input ref={fileRef} type="file" accept="video/mp4,video/webm,video/quicktime" className="hidden" data-testid="player-file"
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (!file) return;
                setNotice(null);
                setPlaying(false);
                setVideo({ url: URL.createObjectURL(file), name: file.name });
              }} />
            {video ? (
              <>
                <span className="min-w-0 flex-1 truncate text-xs text-muted-foreground">{video.name} · stays on this device</span>
                <Button variant="outline" className="h-10 rounded-full" onClick={() => { setVideo(null); setNotice(null); }}>
                  <X aria-hidden="true" /> Remove video
                </Button>
              </>
            ) : (
              <Button variant="outline" className="h-10 rounded-full" onClick={() => fileRef.current?.click()}>
                <Upload aria-hidden="true" /> Try with a video from this device
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
