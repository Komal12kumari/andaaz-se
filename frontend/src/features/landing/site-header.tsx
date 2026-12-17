"use client";

import { Menu, X } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Logo } from "@/components/brand/logo";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const links = [
  { href: "/#how-it-works", label: "How it works" },
  { href: "/#recipes", label: "Explore recipes" },
  { href: "/#our-story", label: "Our story" },
  { href: "/sign-in", label: "Sign in" },
];

export function SiteHeader() {
  const [open, setOpen] = useState(false);
  return (
    <header className="sticky top-0 z-40 border-b bg-ivory/95">
      <div className="mx-auto flex h-18 max-w-6xl items-center justify-between px-5">
        <Logo />
        <nav aria-label="Main" className="hidden items-center gap-8 lg:flex">
          {links.map((l) => (
            <Link key={l.href} href={l.href} className="text-sm text-charcoal transition-colors hover:text-terracotta-deep">
              {l.label}
            </Link>
          ))}
          <Link href="/upload" className={cn(buttonVariants(), "h-10 rounded-full px-5")}>
            Start preserving
          </Link>
        </nav>
        <button
          type="button"
          className="grid size-11 place-items-center rounded-full lg:hidden"
          onClick={() => setOpen(!open)}
          aria-expanded={open}
          aria-controls="mobile-nav"
          aria-label={open ? "Close menu" : "Open menu"}
        >
          {open ? <X aria-hidden="true" /> : <Menu aria-hidden="true" />}
        </button>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Mobile" className="flex flex-col gap-1 border-t px-5 py-4 lg:hidden">
          {links.map((l) => (
            <Link key={l.href} href={l.href} onClick={() => setOpen(false)} className="rounded-lg py-3 text-charcoal">
              {l.label}
            </Link>
          ))}
          <Link href="/upload" className={cn(buttonVariants(), "mt-2 h-12 rounded-full")}>
            Start preserving
          </Link>
        </nav>
      )}
    </header>
  );
}
