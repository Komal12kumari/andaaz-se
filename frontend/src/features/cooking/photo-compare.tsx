"use client";

import { useMutation } from "@tanstack/react-query";
import { Camera, Check, CircleHelp, Loader2, ScanSearch, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { RecipeFrame } from "@/components/recipe/recipe-frame";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { useHealth } from "@/hooks/use-recipes";
import { recipes } from "@/services/recipes";
import type { PhotoComparison, SavedRecipe, Step } from "@/types/recipe";

/** Re-encodes the chosen photo as a modest JPEG. Phone photos are large, and carry location in their metadata. */
async function toJpeg(file: File): Promise<Blob> {
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" }).catch(() => {
    throw new Error("This browser couldn’t read that photo. Try a JPEG or PNG.");
  });
  const scale = Math.min(1, 1280 / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return new Promise((resolve, reject) =>
    canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("This browser couldn’t prepare that photo."))), "image/jpeg", 0.85),
  );
}

const verdicts: Record<PhotoComparison["verdict"], { title: string; Icon: typeof Check; className: string }> = {
  looks_similar: { title: "Looks a lot like theirs", Icon: Check, className: "border-olive/40 bg-olive/10" },
  looks_different: { title: "Looks a bit different", Icon: TriangleAlert, className: "border-turmeric/60 bg-[#fff8eb]" },
  cannot_tell: { title: "Can’t tell from this photo", Icon: CircleHelp, className: "bg-sand" },
};

function Result({ result }: { result: PhotoComparison }) {
  const { title, Icon, className } = verdicts[result.verdict];
  const lists = [
    { heading: "What matches", items: result.similar },
    { heading: "What’s different", items: result.different },
  ].filter((l) => l.items.length > 0);
  return (
    <div data-testid="compare-result" role="status" className={`space-y-3 rounded-2xl border p-4 ${className}`}>
      <p className="flex items-center gap-2 font-heading text-xl text-charcoal"><Icon className="size-5" aria-hidden="true" />{title}</p>
      {lists.map((l) => (
        <div key={l.heading}>
          <p className="text-xs font-medium uppercase tracking-wider text-muted-foreground">{l.heading}</p>
          <ul className="mt-1 space-y-1 text-sm text-charcoal">{l.items.map((t, i) => <li key={i}>{t}</li>)}</ul>
        </div>
      ))}
      {result.suggestion && <p className="text-sm text-charcoal"><span className="font-medium">Try: </span>{result.suggestion}</p>}
      <p className="text-xs text-muted-foreground">An AI compared two pictures. Lighting changes a lot, so trust your nose and your family over this.</p>
    </div>
  );
}

export function PhotoCompare({ recipe, step, open, onClose }: { recipe: SavedRecipe; step: Step; open: boolean; onClose: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const { data: health } = useHealth();
  const check = useMutation({
    mutationFn: async (photo: File) => recipes.compare(recipe.id, step.order, await toJpeg(photo)),
  });
  useEffect(() => {
    if (!preview) return;
    return () => URL.revokeObjectURL(preview);
  }, [preview]);

  const unavailable = recipe.is_demo || !recipe.has_video
    ? "This sample has no video to compare with. Photo checks work on recipes made from your own videos."
    : health && !health.ai_processing_available
      ? "AI processing is switched off on this server, so photos can’t be compared."
      : null;
  // A result belongs to the step it was asked about.
  const [resultStep, setResultStep] = useState(step.order);
  if (resultStep !== step.order) {
    setResultStep(step.order);
    check.reset();
  }

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto p-5 sm:max-w-2xl">
        <DialogTitle className="pr-8 text-2xl text-maroon">How does yours look?</DialogTitle>
        <DialogDescription>{step.checkpoint ?? "Compare your pan with this step."}</DialogDescription>
        <div className="grid gap-4 sm:grid-cols-2">
          <figure>
            <RecipeFrame recipe={recipe} time={step.end_s} progress={step.order / recipe.steps.length} className="aspect-[4/3] rounded-xl" />
            <figcaption className="mt-2 text-xs text-muted-foreground">Reference for step {step.order}</figcaption>
          </figure>
          <figure>
            {preview ? (
              // eslint-disable-next-line @next/next/no-img-element -- local object URL, nothing to optimise
              <img src={preview} alt="Your cooking right now" className="aspect-[4/3] w-full rounded-xl object-cover" />
            ) : (
              <button type="button" onClick={() => input.current?.click()} className="grid aspect-[4/3] w-full place-items-center rounded-xl border border-dashed bg-sand/50 text-sm text-terracotta-deep">
                <span className="text-center"><Camera className="mx-auto mb-2 size-8" aria-hidden="true" />Add a photo of your pan</span>
              </button>
            )}
            <figcaption className="mt-2 text-xs text-muted-foreground">Yours. It stays on this device unless you ask for a comparison.</figcaption>
          </figure>
        </div>
        <input ref={input} type="file" accept="image/*" capture="environment" className="hidden" data-testid="compare-file"
          onChange={(e) => {
            const chosen = e.target.files?.[0];
            e.target.value = "";
            if (!chosen) return;
            setFile(chosen);
            setPreview(URL.createObjectURL(chosen));
            check.reset();
          }} />
        <div className="flex flex-wrap items-center gap-2">
          {preview && <Button variant="outline" className="h-11 rounded-full px-4" disabled={check.isPending} onClick={() => input.current?.click()}>Choose another photo</Button>}
          <Button className="h-11 rounded-full px-5" disabled={!file || !health || !!unavailable || check.isPending} onClick={() => file && check.mutate(file)}>
            {check.isPending ? <Loader2 className="animate-spin" aria-hidden="true" /> : <ScanSearch aria-hidden="true" />}
            {check.isPending ? "Comparing…" : "Compare with the video"}
          </Button>
        </div>
        {unavailable ? (
          <p data-testid="compare-unavailable" className="text-xs leading-relaxed text-[#704709]">{unavailable}</p>
        ) : (
          <p className="text-xs leading-relaxed text-muted-foreground">Comparing sends this photo and one frame from your video to {health?.mode === "free" ? "Google Gemini" : "Amazon Bedrock"}. The photo isn’t saved.</p>
        )}
        {check.error && <p role="alert" className="text-sm text-destructive">{check.error.message}</p>}
        {check.data && <Result result={check.data} />}
        <p className="text-xs text-muted-foreground">How food looks can’t tell you whether it is safe to eat or what its internal temperature is.</p>
      </DialogContent>
    </Dialog>
  );
}
