import type { Metadata } from "next";
import Image from "next/image";
import { AppShell } from "@/components/layout/app-shell";
import { photoCredits } from "@/lib/photos";

export const metadata: Metadata = { title: "Photo credits" };

export default function CreditsPage() {
  return (
    <AppShell>
      <main className="mx-auto max-w-3xl px-5 py-12">
        <h1 className="text-4xl text-maroon">Photo credits</h1>
        <p className="mt-4 leading-relaxed text-muted-foreground">
          Food photographs are used under Creative Commons licenses, resized and converted to WebP, and cropped by the layout. They show the dishes, not the fictional families in our demo recipes. All illustrations are original.
        </p>
        <ul className="mt-8 divide-y rounded-2xl border bg-card">
          {photoCredits.map((p) => (
            <li key={p.src} className="flex items-center gap-4 p-4">
              <span className="relative size-20 shrink-0 overflow-hidden rounded-xl">
                <Image src={p.src} alt="" fill sizes="80px" className="object-cover" />
              </span>
              <p className="min-w-0 text-sm">
                <a href={p.sourceUrl} target="_blank" rel="noreferrer" className="font-medium text-charcoal underline underline-offset-2">{p.title}</a>
                <span className="block text-muted-foreground">
                  by {p.creator} · <a href={p.licenseUrl} target="_blank" rel="noreferrer" className="underline underline-offset-2">{p.license}</a>
                </span>
              </p>
            </li>
          ))}
        </ul>
      </main>
    </AppShell>
  );
}
