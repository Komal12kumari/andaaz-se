"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Check, FileText, Film } from "lucide-react";
import { useState } from "react";
import { ConfidenceBadge, DemoBadge } from "@/components/recipe/badges";
import { formatTimestamp } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { Interpretation } from "@/types/recipe";

export function AndaazDemo({ items }: { items: Interpretation[] }) {
  const [activeId, setActiveId] = useState(items[0].id);
  const item = items.find((i) => i.id === activeId) ?? items[0];

  return (
    <div>
      <div role="group" aria-label="Choose an instruction" className="flex flex-wrap gap-2">
        {items.map((i) => (
          <button
            key={i.id}
            type="button"
            aria-pressed={i.id === item.id}
            onClick={() => setActiveId(i.id)}
            className={cn(
              "min-h-11 rounded-full border px-4 text-sm transition-colors",
              i.id === item.id ? "border-maroon bg-maroon text-white" : "bg-card text-charcoal hover:border-terracotta",
            )}
          >
            {i.ingredient}
          </button>
        ))}
      </div>

      <AnimatePresence mode="wait" initial={false}>
        <motion.div
          key={item.id}
          data-testid="andaaz-result"
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2 }}
          className="mt-6 grid overflow-hidden rounded-3xl border bg-card shadow-sm md:grid-cols-2"
        >
          <div className="bg-sand p-7 sm:p-10">
            <p className="text-xs uppercase tracking-[0.18em] text-muted-foreground">What was said</p>
            <p lang="hi" className="mt-6 font-hindi text-2xl leading-relaxed text-maroon sm:text-3xl">
              “{item.original_hindi}”
            </p>
            <p className="mt-4 font-heading text-xl italic text-charcoal">{item.original_instruction}</p>
            <p className="mt-2 text-sm text-muted-foreground">{item.translation_en}</p>
            {item.transcript_only && (
              <div className="mt-8 rounded-xl border border-dashed border-maroon/30 p-4">
                <p className="flex items-center gap-2 text-[11px] font-medium uppercase tracking-wider text-maroon">
                  <FileText className="size-4" aria-hidden="true" /> From the words only
                </p>
                <p className="mt-2 text-sm leading-relaxed text-charcoal">{item.transcript_only.understanding}</p>
              </div>
            )}
          </div>
          <div className="p-7 sm:p-10">
            <div className="flex items-center justify-between gap-3">
              <p className="flex items-center gap-2 text-xs uppercase tracking-[0.18em] text-muted-foreground">
                <Film className="size-4" aria-hidden="true" /> From the words and the video
              </p>
              <DemoBadge />
            </div>
            {item.estimated_quantity ? (
              <p className="mt-6 font-heading text-3xl text-charcoal">{item.estimated_quantity}</p>
            ) : (
              <p className="mt-6 font-heading text-3xl text-terracotta-deep">No estimate given</p>
            )}
            <div className="mt-3">
              <ConfidenceBadge confidence={item.confidence} />
            </div>
            <ul className="mt-6 space-y-2.5">
              {item.evidence.map((e) => (
                <li key={e} className="flex gap-2.5 text-sm text-charcoal">
                  <Check className="mt-0.5 size-4 shrink-0 text-olive" aria-hidden="true" />
                  {e}
                </li>
              ))}
            </ul>
            <p className="mt-6 border-t pt-5 text-sm leading-relaxed text-muted-foreground">{item.reasoning_summary}</p>
            {item.question && (
              <p className="mt-4 text-sm font-medium text-maroon">For the family: {item.question}</p>
            )}
            <p className="mt-4 text-xs text-muted-foreground">
              Hand-written sample, no video attached. Evidence window{" "}
              <span className="tabular-nums">{formatTimestamp(item.window_start)} to {formatTimestamp(item.window_end)}</span>.
            </p>
          </div>
        </motion.div>
      </AnimatePresence>
    </div>
  );
}
