import { Ear, Eye, HelpCircle, Sparkles, type LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Confidence, QuantitySource } from "@/types/recipe";

const sources: Record<QuantitySource, { label: string; Icon: LucideIcon; className: string }> = {
  spoken: { label: "Spoken", Icon: Ear, className: "bg-maroon/10 text-maroon" },
  observed: { label: "Observed", Icon: Eye, className: "bg-olive/15 text-olive-deep" },
  inferred: { label: "Inferred by AI", Icon: Sparkles, className: "bg-turmeric/20 text-[#704709]" },
  unknown: { label: "Needs confirmation", Icon: HelpCircle, className: "bg-terracotta/12 text-[#8f3c21]" },
};

export function SourceBadge({ source }: { source: QuantitySource }) {
  const { label, Icon, className } = sources[source];
  return (
    <span className={cn("inline-flex shrink-0 items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium", className)}>
      <Icon className="size-3.5" aria-hidden="true" />
      {label}
    </span>
  );
}

const levels: Record<Confidence, number> = { low: 1, medium: 2, high: 3 };

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  return (
    <span className="inline-flex items-center gap-2 text-xs font-medium text-charcoal">
      <span className="flex gap-1" aria-hidden="true">
        {[1, 2, 3].map((n) => (
          <span key={n} className={cn("h-1.5 w-4 rounded-full", n <= levels[confidence] ? "bg-olive" : "bg-border")} />
        ))}
      </span>
      <span className="capitalize">{confidence} confidence</span>
    </span>
  );
}

export function DemoBadge({ className }: { className?: string }) {
  return (
    <span className={cn("inline-flex items-center rounded-full border border-turmeric/50 bg-[#fff8eb] px-2.5 py-1 text-[11px] font-medium uppercase tracking-wider text-[#704709]", className)}>
      Demo data
    </span>
  );
}
