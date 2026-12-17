import { ArrowRight, BookHeart, Ear, Eye, HelpCircle, ScanSearch, Sparkles, Video } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/brand/logo";

import { HeroArt } from "@/components/illustrations/hero-art";
import { buttonVariants } from "@/components/ui/button";
import { AndaazExample, Checkpoints, FeaturedRecipes } from "@/features/landing/sample-sections";
import { SiteHeader } from "@/features/landing/site-header";
import { cn } from "@/lib/utils";

const eyebrow = "text-xs font-medium uppercase tracking-[0.22em] text-terracotta-deep";

const howItWorks = [
  { Icon: Video, title: "Record them cooking", text: "Prop up a phone and let them talk the way they always do. No script, no measuring cups." },
  { Icon: ScanSearch, title: "We watch and listen together", text: "Each instruction is matched to the moment in the video where it happens, including what their hands are doing." },
  { Icon: BookHeart, title: "You confirm, it's kept", text: "Anything uncertain comes back as a question for the family. What you confirm becomes the recipe." },
];

const engine = [
  { Icon: Ear, title: "Spoken", text: "Their exact words, kept in their language. Never paraphrased away." },
  { Icon: Eye, title: "Observed", text: "What the camera can actually see: the spoon, the scoop, the colour in the pan." },
  { Icon: Sparkles, title: "Inferred", text: "An estimate, only where the footage supports one, always labelled as an estimate." },
  { Icon: HelpCircle, title: "Unknown", text: "If there is no evidence, the quantity stays empty. We would rather ask than invent." },
];

const sampleId = "gajar-ka-halwa";

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main>
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-16 lg:grid-cols-[1.1fr_.9fr] lg:py-24">
          <div>
            <p className={eyebrow}>Preserving generations of love, one recipe at a time</p>
            <h1 className="mt-6 text-5xl leading-[1.08] text-maroon sm:text-6xl lg:text-7xl">
              Some recipes were <em className="text-terracotta">never</em> written down.
            </h1>
            <p className="mt-7 max-w-xl text-lg leading-relaxed text-muted-foreground">
              Turn your family’s cooking videos into recipes you can follow, preserve and pass on for generations.
            </p>
            <div className="mt-9 flex flex-col gap-3 sm:flex-row">
              <Link href="/upload" className={cn(buttonVariants(), "h-12 rounded-full px-7 text-base")}>
                Preserve a Recipe
                <ArrowRight aria-hidden="true" />
              </Link>
              <Link href={`/recipes/${sampleId}`} className={cn(buttonVariants({ variant: "outline" }), "h-12 rounded-full bg-transparent px-7 text-base")}>
                Explore a Sample Recipe
              </Link>
            </div>
          </div>
          <figure className="mx-auto w-full max-w-md">
            <HeroArt className="h-auto w-full" />
            <figcaption className="mt-4 text-center font-heading text-lg italic text-muted-foreground">
              “Beta, namak? Andaaz se.”
            </figcaption>
          </figure>
        </section>

        <section id="how-it-works" className="border-y bg-white">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <p className={eyebrow}>How it works</p>
            <h2 className="mt-4 max-w-2xl text-4xl text-charcoal sm:text-5xl">From her kitchen to your cookbook</h2>
            <ol className="mt-14 grid gap-12 md:grid-cols-3">
              {howItWorks.map(({ Icon, title, text }, i) => (
                <li key={title} className="border-t border-maroon/25 pt-6">
                  <div className="flex items-center justify-between">
                    <span className="font-heading text-5xl text-turmeric">0{i + 1}</span>
                    <Icon className="size-7 text-maroon" aria-hidden="true" />
                  </div>
                  <h3 className="mt-6 text-2xl text-charcoal">{title}</h3>
                  <p className="mt-3 leading-relaxed text-muted-foreground">{text}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        <section id="see-what-ai-understood" className="mx-auto max-w-6xl px-5 py-20">
          <p className={eyebrow}>See what AI understood</p>
          <h2 className="mt-4 max-w-2xl text-4xl text-charcoal sm:text-5xl">How much is “thoda sa”?</h2>
          <p className="mb-9 mt-5 max-w-2xl leading-relaxed text-muted-foreground">
            Five moments from our sample gajar ka halwa. Pick one to see the words, the evidence, and how far we are willing to go with an estimate.
          </p>
          <AndaazExample />
          <div className="mt-8 text-center">
            <Link href={`/recipes/${sampleId}/understood`} className={cn(buttonVariants(), "h-12 rounded-full px-7 text-base")}>
              Try the full experience
              <ArrowRight aria-hidden="true" />
            </Link>
          </div>
        </section>

        <section className="bg-maroon text-ivory">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <p className="text-xs font-medium uppercase tracking-[0.22em] text-turmeric">The Andaaz Engine</p>
            <h2 className="mt-4 max-w-2xl text-4xl sm:text-5xl">A recipe that tells you how it knows</h2>
            <p className="mt-5 max-w-2xl leading-relaxed text-ivory/80">
              Andaaz is judgement earned over decades. The engine lines up speech with video, then keeps four kinds of knowledge separate so a guess is never mistaken for her word.
            </p>
            <dl className="mt-14 grid gap-px overflow-hidden rounded-3xl bg-ivory/15 sm:grid-cols-2 lg:grid-cols-4">
              {engine.map(({ Icon, title, text }) => (
                <div key={title} className="bg-maroon p-7">
                  <dt>
                    <Icon className="size-6 text-turmeric" aria-hidden="true" />
                    <span className="mt-5 block font-heading text-2xl">{title}</span>
                  </dt>
                  <dd className="mt-3 text-sm leading-relaxed text-ivory/80">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </section>

        <Checkpoints />

        <section id="recipes" className="border-t bg-white">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <div className="flex flex-wrap items-end justify-between gap-5">
              <div>
                <p className={eyebrow}>Featured sample recipes</p>
                <h2 className="mt-4 text-4xl text-charcoal sm:text-5xl">A winter table</h2>
              </div>
              <Link href="/dashboard" className="inline-flex min-h-11 items-center gap-2 text-sm font-medium text-terracotta-deep hover:underline">
                Open the demo cookbook
                <ArrowRight className="size-4" aria-hidden="true" />
              </Link>
            </div>
            <FeaturedRecipes />
          </div>
        </section>

        <section id="our-story" className="mx-auto max-w-3xl px-5 py-24 text-center">
          <p className={eyebrow}>Our story</p>
          <h2 className="mt-4 text-4xl text-maroon sm:text-5xl">Virasat means inheritance</h2>
          <div className="mt-8 space-y-5 text-lg leading-relaxed text-muted-foreground">
            <p>
              In most Indian homes the best cookbook is a person. She knows the dal is ready by its smell and the ghee is hot by its sound, and if you ask her how much, she will tell you: enough.
            </p>
            <p>
              That knowledge usually survives one kitchen at a time, for as long as someone is standing next to her. We are building Virasat AI so that it can survive a little longer, in her own words and with her own hands in the frame.
            </p>
          </div>
        </section>

        <section className="px-5 pb-20">
          <div className="mx-auto max-w-6xl rounded-4xl bg-sand px-6 py-16 text-center sm:py-20">
            <h2 className="text-4xl text-charcoal sm:text-5xl">Ask her to cook it one more time.</h2>
            <p className="mx-auto mt-5 max-w-xl leading-relaxed text-muted-foreground">
              And this time, press record.
            </p>
            <Link href="/upload" className={cn(buttonVariants(), "mt-8 h-12 rounded-full px-8 text-base")}>
              Preserve a Recipe
            </Link>
          </div>
        </section>
      </main>

      <footer className="bg-charcoal text-ivory">
        <div className="mx-auto flex max-w-6xl flex-col gap-8 px-5 py-12 sm:flex-row sm:items-center sm:justify-between">
          <Logo inverted className="self-start" />
          <nav aria-label="Footer" className="flex flex-wrap gap-x-7 gap-y-3 text-sm text-ivory/80">
            <Link href="/#how-it-works" className="hover:text-ivory">How it works</Link>
            <Link href="/#recipes" className="hover:text-ivory">Explore recipes</Link>
            <Link href="/#our-story" className="hover:text-ivory">Our story</Link>
            <Link href="/dashboard" className="hover:text-ivory">Dashboard</Link>
            <Link href="/credits" className="hover:text-ivory">Photo credits</Link>
          </nav>
        </div>
        <p className="mx-auto max-w-6xl border-t border-ivory/15 px-5 py-6 text-xs text-ivory/60">
          Built for the AWS Winter Hackathon. Recipes, people and AI outputs shown on this site are illustrative demo data.
        </p>
      </footer>
    </>
  );
}
