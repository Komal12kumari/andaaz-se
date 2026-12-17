"use client";

import { Dialog, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog";
import { formatTimestamp } from "@/lib/format";
import type { Recipe } from "@/types/recipe";
import { Player, type Segment } from "./player";

export function ReplayDialog({ recipe, segment, onClose }: {
  recipe: Recipe;
  segment: Segment | null;
  onClose: () => void;
}) {
  return (
    <Dialog open={segment !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-h-[92dvh] overflow-y-auto sm:max-w-xl">
        <DialogTitle className="pr-8 text-xl">
          {recipe.title}
          {segment && <span className="ml-2 font-sans text-sm tabular-nums text-muted-foreground">{formatTimestamp(segment.start)} to {formatTimestamp(segment.end)}</span>}
        </DialogTitle>
        <DialogDescription>Replaying this part of the recipe.</DialogDescription>
        {segment && <Player recipe={recipe} segment={segment} />}
      </DialogContent>
    </Dialog>
  );
}
