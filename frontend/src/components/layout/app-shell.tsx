"use client";

import { BookHeart, Home, LayoutGrid, Plus, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Logo } from "@/components/brand/logo";
import { useHealth } from "@/hooks/use-recipes";
import { AccountLink } from "./account-link";
import { cn } from "@/lib/utils";

const items: { href: string; label: string; Icon: LucideIcon; match: (p: string) => boolean }[] = [
  { href: "/", label: "Home", Icon: Home, match: (p) => p === "/" },
  { href: "/dashboard", label: "Cookbook", Icon: LayoutGrid, match: (p) => p === "/dashboard" || p.startsWith("/recipes") },
  { href: "/vault", label: "Family vault", Icon: BookHeart, match: (p) => p.startsWith("/vault") },
  { href: "/upload", label: "Preserve", Icon: Plus, match: (p) => p === "/upload" || p === "/processing" || p.startsWith("/jobs") },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const { data: health } = useHealth();
  return (
    <div className="min-h-screen pb-20 md:pb-0">
      <header className="sticky top-0 z-40 border-b bg-white">
        <div className="mx-auto flex h-18 max-w-6xl items-center justify-between px-5">
          <Logo />
          <nav aria-label="App" className="hidden items-center gap-1 md:flex">
            {items.map(({ href, label, Icon, match }) => (
              <Link key={href} href={href} aria-current={match(path) ? "page" : undefined}
                className={cn("inline-flex h-11 items-center gap-2 rounded-full px-4 text-sm transition-colors",
                  match(path) ? "bg-sand text-maroon" : "text-charcoal hover:text-terracotta-deep")}>
                <Icon className="size-4" aria-hidden="true" />
                {label}
              </Link>
            ))}
          </nav>
          <AccountLink />
        </div>
      </header>
      {children}
      <footer className="mx-auto mt-8 max-w-6xl px-5 py-6 text-xs text-muted-foreground">
        {health?.accounts ? "Your family’s private cookbook." : "Demo cookbook, saved on your local Virasat server."}{" "}
        <Link href="/credits" className="underline underline-offset-2">Photo credits</Link>
      </footer>
      <nav aria-label="App tabs" className="fixed inset-x-0 bottom-0 z-40 grid grid-cols-4 border-t bg-white pb-[env(safe-area-inset-bottom)] md:hidden">
        {items.map(({ href, label, Icon, match }) => (
          <Link key={href} href={href} aria-current={match(path) ? "page" : undefined}
            className={cn("flex min-h-16 flex-col items-center justify-center gap-1 text-[11px]",
              match(path) ? "text-maroon" : "text-muted-foreground")}>
            <Icon className="size-5" aria-hidden="true" />
            {label}
          </Link>
        ))}
      </nav>
    </div>
  );
}
