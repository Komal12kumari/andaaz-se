"use client";

import { ImageOff } from "lucide-react";
import { Frame } from "@/components/recipe/frame";
import { useFrames } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Recipe } from "@/types/recipe";

/**
 * What the video looked like at `time`. Samples have no recording and get a labelled illustration;
 * a real recipe shows a frame extracted from its video, or nothing. It never falls back to artwork.
 */
export function RecipeFrame({ recipe, time, progress, className }: {
  recipe: Recipe;
  time: number;
  progress: number;
  className?: string;
}) {
  const { data } = useFrames(recipe.id, !recipe.is_demo);
  if (recipe.is_demo) return <Frame art={recipe.art} time={time} progress={progress} className={className} />;

  // Near-identical frames are stored once, under the first time they appeared, so look backwards.
  const frame = data?.findLast((f) => f.t <= time + 0.05) ?? data?.[0];
  return (
    <div className={cn("relative aspect-video overflow-hidden bg-charcoal", className)}>
      {frame ? (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, must not go through the image optimiser */}
          <img src={frame.url} alt={`Frame from the video at ${formatTimestamp(frame.t)}`} data-testid="video-frame" className="h-full w-full object-contain" />
          <span className="absolute bottom-2 left-2 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-medium text-white">
            <span className="tabular-nums">{formatTimestamp(frame.t)}</span> · From your video
          </span>
        </>
      ) : (
        <span className="grid h-full place-items-center text-xs text-ivory/70">
          <span className="text-center"><ImageOff className="mx-auto mb-2 size-6" aria-hidden="true" />{data ? "No frame for this moment" : "Loading frame…"}</span>
        </span>
      )}
    </div>
  );
}
