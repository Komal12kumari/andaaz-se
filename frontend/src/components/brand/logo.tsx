import Link from "next/link";
import { cn } from "@/lib/utils";

export function Logo({ className, inverted = false }: { className?: string; inverted?: boolean }) {
  return (
    <Link href="/" className={cn("inline-flex items-center gap-2.5 rounded-lg", className)}>
      <svg viewBox="0 0 40 40" className="size-9" aria-hidden="true">
        <rect width="40" height="40" rx="12" fill={inverted ? "#FAF7F2" : "#702E2E"} />
        <path d="M9 21h22c-1 7-5 10-11 10S10 28 9 21z" fill="#C65D3B" />
        <path d="M16 17c-4-4 3-6 0-10M24 17c-4-4 3-6 0-10" fill="none" stroke="#E9A23B" strokeWidth="2.5" strokeLinecap="round" />
      </svg>
      <span className="leading-none">
        <span className={cn("block font-heading text-xl font-semibold", inverted ? "text-ivory" : "text-maroon")}>
          Virasat AI
        </span>
        <span className={cn("mt-1 block text-[10px] uppercase tracking-[0.22em]", inverted ? "text-ivory/75" : "text-muted-foreground")}>
          Andaaz Se
        </span>
      </span>
    </Link>
  );
}
