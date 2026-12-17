import { ArrowLeft, type LucideIcon } from "lucide-react";
import Link from "next/link";
import { Logo } from "@/components/brand/logo";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface Props {
  Icon: LucideIcon;
  title: string;
  text: string;
  href: string;
  action: string;
}

export function ComingSoon({ Icon, title, text, href, action }: Props) {
  return (
    <div className="flex min-h-screen flex-col px-5 py-6">
      <Logo className="self-start" />
      <main className="m-auto max-w-lg py-16 text-center">
        <span className="mx-auto grid size-20 place-items-center rounded-full bg-sand text-maroon">
          <Icon className="size-9" aria-hidden="true" />
        </span>
        <h1 className="mt-8 text-4xl text-maroon">{title}</h1>
        <p className="mt-5 leading-relaxed text-muted-foreground">{text}</p>
        <div className="mt-9 flex flex-col items-center gap-3">
          <Link href={href} className={cn(buttonVariants(), "h-12 rounded-full px-7")}>
            {action}
          </Link>
          <Link href="/" className="inline-flex min-h-11 items-center gap-2 text-sm text-terracotta-deep">
            <ArrowLeft className="size-4" aria-hidden="true" />
            Back to home
          </Link>
        </div>
      </main>
    </div>
  );
}
