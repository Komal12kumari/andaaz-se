import { ArrowRight, BookHeart, Ear, Eye, HelpCircle, ScanSearch, Sparkles, Video } from "lucide-react";
import Image from "next/image";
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

const phrases = ["thoda sa", "andaaz se", "itna sa", "ek chutki", "ek mutthi", "jab rang aisa ho jaye", "jab tak khushboo aaye", "bas, ho gaya"];

const lights = Array.from({ length: 14 }, (_, i) => i);

export default function HomePage() {
  return (
    <>
      <SiteHeader />
      <main>
        <section className="hero-glow relative isolate overflow-hidden text-ivory">
          <div aria-hidden="true" className="absolute inset-x-0 top-0 flex justify-between px-3">
            {lights.map((i) => (
              <span key={i} className={cn("flex flex-col items-center", i > 6 && "max-sm:hidden")}>
                <span className="w-px bg-ivory/25" style={{ height: 14 + ((i * 7) % 4) * 9 }} />
                <span className="festive-light size-2.5 rounded-full bg-turmeric" style={{ animationDelay: `${(i % 5) * 0.55}s` }} />
              </span>
            ))}
          </div>
          <div className="mx-auto grid max-w-6xl items-center gap-14 px-5 pb-20 pt-20 lg:grid-cols-[1.08fr_.92fr] lg:pb-28 lg:pt-24">
            <div className="hero-enter">
              <p className="inline-flex items-center gap-2 rounded-full border border-turmeric/35 bg-white/5 px-4 py-2 text-[11px] font-medium uppercase tracking-[0.18em] text-turmeric">
                <Sparkles className="size-3.5 shrink-0" aria-hidden="true" />
                Preserving generations of love, one recipe at a time
              </p>
              <h1 className="mt-7 text-5xl leading-[1.06] sm:text-6xl lg:text-7xl">
                Some recipes were <em className="text-turmeric">never</em> written down.
              </h1>
              <p className="mt-7 max-w-xl text-lg leading-relaxed text-ivory/80">
                Turn your family’s cooking videos into recipes you can follow, preserve and pass on for generations.
              </p>
              <div className="mt-9 flex flex-col gap-3 sm:flex-row">
                <Link href="/upload" className={cn(buttonVariants(), "h-13 rounded-full bg-turmeric px-8 text-base text-charcoal shadow-[0_8px_40px_-6px] shadow-turmeric/60 transition-transform hover:-translate-y-0.5 hover:bg-turmeric/90")}>
                  Preserve a Recipe
                  <ArrowRight aria-hidden="true" />
                </Link>
                <Link href={`/recipes/${sampleId}`} className={cn(buttonVariants({ variant: "outline" }), "h-13 rounded-full border-ivory/35 bg-white/5 px-8 text-base text-ivory transition-transform hover:-translate-y-0.5 hover:bg-white/15 hover:text-ivory")}>
                  Explore a Sample Recipe
                </Link>
              </div>
              <ul className="mt-10 flex flex-wrap gap-x-7 gap-y-3 text-sm text-ivory/75">
                <li className="flex items-center gap-2"><Ear className="size-4 text-turmeric" aria-hidden="true" /> Her exact words</li>
                <li className="flex items-center gap-2"><Eye className="size-4 text-turmeric" aria-hidden="true" /> What her hands did</li>
                <li className="flex items-center gap-2"><HelpCircle className="size-4 text-turmeric" aria-hidden="true" /> No invented amounts</li>
              </ul>
            </div>
            <figure className="relative mx-auto w-full max-w-md">
              <div aria-hidden="true" className="absolute inset-6 -z-10 rounded-full bg-turmeric/35 blur-3xl" />
              <HeroArt className="h-auto w-full drop-shadow-2xl" />
              <div className="float-card absolute -left-1 top-[18%] max-w-52 rounded-2xl rounded-br-sm bg-white p-4 text-charcoal shadow-2xl sm:-left-10">
                <p className="text-[10px] font-medium uppercase tracking-[0.16em] text-muted-foreground">Dadi says</p>
                <p lang="hi" className="mt-1 font-hindi text-lg text-maroon">“थोड़ा सा घी डाल दो”</p>
                <p className="mt-0.5 text-xs text-muted-foreground">Add a little ghee</p>
              </div>
              <div className="float-card absolute -right-1 bottom-[20%] max-w-52 rounded-2xl rounded-tl-sm bg-charcoal p-4 text-ivory shadow-2xl ring-1 ring-turmeric/40 [animation-delay:-3s] sm:-right-8">
                <p className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.16em] text-turmeric">
                  <ScanSearch className="size-3.5" aria-hidden="true" /> The video shows
                </p>
                <p className="mt-1 font-heading text-lg leading-snug">One heaped scoop, small steel spoon</p>
                <p className="mt-1.5 text-[10px] text-ivory/60">Sample recipe · demo data</p>
              </div>
              <figcaption className="mt-5 text-center font-heading text-lg italic text-ivory/75">
                “Beta, namak? Andaaz se.”
              </figcaption>
            </figure>
          </div>
        </section>

        <div aria-hidden="true" className="overflow-hidden bg-turmeric py-3.5 text-charcoal">
          <div className="marquee flex w-max">
            {[0, 1].map((copy) => (
              <div key={copy} className="flex shrink-0 items-center">
                {phrases.map((phrase) => (
                  <span key={phrase} className="flex items-center gap-8 pr-8 font-heading text-xl italic">
                    {phrase}
                    <Sparkles className="size-4" />
                  </span>
                ))}
              </div>
            ))}
          </div>
        </div>

        <section id="how-it-works" className="border-y bg-white">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <p className={eyebrow}>How it works</p>
            <h2 className="mt-4 max-w-2xl text-4xl text-charcoal sm:text-5xl">From her kitchen to your cookbook</h2>
            <ol className="mt-14 grid gap-6 md:grid-cols-3">
              {howItWorks.map(({ Icon, title, text }, i) => (
                <li key={title} className="reveal rounded-3xl border bg-ivory p-7 transition-[box-shadow,border-color] duration-300 hover:border-turmeric hover:shadow-xl hover:shadow-maroon/10">
                  <div className="flex items-center justify-between">
                    <span className="font-heading text-5xl text-turmeric">0{i + 1}</span>
                    <span className="grid size-13 place-items-center rounded-2xl bg-maroon text-turmeric"><Icon className="size-6" aria-hidden="true" /></span>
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
                <div key={title} className="bg-maroon p-7 transition-colors duration-300 hover:bg-[#843838]">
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
          <div className="reveal relative isolate mx-auto max-w-6xl overflow-hidden rounded-4xl bg-charcoal px-6 py-20 text-center text-ivory sm:py-28">
            <Image src="/photos/halwa.webp" alt="" fill sizes="(min-width: 1152px) 1152px, 100vw" className="-z-20 object-cover" />
            <div aria-hidden="true" className="absolute inset-0 -z-10 bg-gradient-to-b from-charcoal/80 via-maroon/80 to-charcoal/90" />
            <h2 className="text-4xl sm:text-6xl">Ask her to cook it one more time.</h2>
            <p className="mx-auto mt-5 max-w-xl text-lg leading-relaxed text-ivory/85">
              And this time, press record.
            </p>
            <Link href="/upload" className={cn(buttonVariants(), "mt-9 h-13 rounded-full bg-turmeric px-9 text-base text-charcoal shadow-[0_8px_40px_-6px] shadow-turmeric/60 transition-transform hover:-translate-y-0.5 hover:bg-turmeric/90")}>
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
