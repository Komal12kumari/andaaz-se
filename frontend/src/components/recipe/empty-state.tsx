import type { LucideIcon } from "lucide-react";

export function EmptyState({ Icon, title, text }: { Icon: LucideIcon; title: string; text: string }) {
  return (
    <div className="rounded-2xl border border-dashed bg-card/60 px-6 py-10 text-center">
      <Icon className="mx-auto size-8 text-terracotta" aria-hidden="true" />
      <p className="mt-4 font-heading text-xl text-charcoal">{title}</p>
      <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-muted-foreground">{text}</p>
    </div>
  );
}
