import { paletteFor } from "@/components/illustrations/dish-art";
import { formatTimestamp } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Stand-in for a frame extracted from video. Deliberately illustrated, and labelled,
 * so it can never be mistaken for real evidence. `progress` (0..1) drives the scene.
 */
export function Frame({ art, time, progress, className, label = true }: {
  art: string;
  time: number;
  progress: number;
  className?: string;
  label?: boolean;
}) {
  const p = paletteFor(art);
  const t = Math.min(1, Math.max(0, progress));
  const angle = -55 + t * 130;
  return (
    <div className={cn("relative aspect-video overflow-hidden bg-charcoal", className)}>
      <svg viewBox="0 0 320 180" preserveAspectRatio="xMidYMid slice" className="h-full w-full" aria-hidden="true">
        <rect width="320" height="180" fill="#3a342c" />
        <circle cx="160" cy="92" r="86" fill="#25231f" />
        <circle cx="160" cy="92" r="76" fill="#4a453d" />
        <circle cx="160" cy="92" r="68" fill={p.shade} />
        <circle cx="158" cy="90" r={46 + t * 17} fill={p.food} />
        <path d="M122 92c18-28 58-34 80-8M128 118c22 16 48 16 68-2" fill="none" stroke={p.shade} strokeWidth="5" strokeLinecap="round" opacity=".5" />
        {[[138, 78], [181, 72], [190, 110], [147, 117], [164, 94]].map(([x, y], i) => (
          <ellipse key={i} cx={x} cy={y} rx="10" ry="4.5" fill={p.garnish} opacity={t > i / 6 ? 0.95 : 0.15} transform={`rotate(${i * 41} ${x} ${y})`} />
        ))}
        <g transform={`rotate(${angle} 160 92)`}>
          <rect x="156" y="-12" width="8" height="82" rx="4" fill="#b9bdb5" />
          <ellipse cx="160" cy="76" rx="17" ry="12" fill="#cfd2cb" />
        </g>
      </svg>
      {label && (
        <span className="absolute bottom-2 left-2 rounded-full bg-black/65 px-2 py-0.5 text-[10px] font-medium text-white">
          <span className="tabular-nums">{formatTimestamp(time)}</span> · Illustrative frame
        </span>
      )}
    </div>
  );
}
