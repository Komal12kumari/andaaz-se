"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Info } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { Logo } from "@/components/brand/logo";
import { Cover } from "@/components/recipe/cover";
import { Button, buttonVariants } from "@/components/ui/button";
import { useHealth } from "@/hooks/use-recipes";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { accounts } from "@/services/auth";

type Kind = "sign-in" | "sign-up" | "forgot-password";
/** What the form is asking for right now. Sign-up and forgot-password each have a second step, for the emailed code. */
type Step = Kind | "confirm" | "reset" | "done";
type Field = "name" | "email" | "password" | "code";
type Values = Record<Field, string>;

const email = z.string().trim().pipe(z.email("Enter a valid email address"));
const newPassword = z.string().min(8, "Use at least 8 characters");
const code = z.string().trim().min(1, "Enter the code from the email");
const any = z.string();
const schemas = {
  "sign-in": z.object({ name: any, email, code: any, password: z.string().min(1, "Enter your password") }),
  "sign-up": z.object({ name: z.string().trim().min(1, "Tell us your name"), email, code: any, password: newPassword }),
  "forgot-password": z.object({ name: any, email, code: any, password: any }),
  confirm: z.object({ name: any, email, code, password: any }),
  reset: z.object({ name: any, email, code, password: newPassword }),
  done: z.object({ name: any, email: any, code: any, password: any }),
};

const copy: Record<Step, { title: string; text: string; submit: string; fields: Field[] }> = {
  "sign-in": { title: "Welcome home", text: "Sign in to your family’s cookbook.", submit: "Sign in", fields: ["email", "password"] },
  "sign-up": { title: "Start your virasat", text: "Create a private cookbook for your family.", submit: "Create account", fields: ["name", "email", "password"] },
  "forgot-password": { title: "Forgot your password?", text: "Enter your email and we’ll send you a reset code.", submit: "Send reset code", fields: ["email"] },
  confirm: { title: "Check your email", text: "If that address is new to us, we’ve sent it a code. Enter it to finish creating your account.", submit: "Confirm email", fields: ["code"] },
  reset: { title: "Choose a new password", text: "If there’s an account for that address, we’ve sent it a code.", submit: "Save new password", fields: ["code", "password"] },
  done: { title: "You’re all set", text: "", submit: "", fields: [] },
};

const input = "mt-2 h-12 w-full rounded-xl border border-input bg-white px-4 text-base";
const link = "inline-flex min-h-10 items-center text-terracotta-deep underline underline-offset-4";

export function AuthForm({ kind }: { kind: Kind }) {
  const { data: health } = useHealth();
  const [step, setStep] = useState<Step>(kind);
  const [show, setShow] = useState(false);
  const [notice, setNotice] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const { register, handleSubmit, resetField, formState: { errors, isSubmitting } } = useForm<Values>({
    resolver: (values, context, options) => zodResolver(schemas[step])(values, context, options),
    defaultValues: { name: "", email: "", password: "", code: "" },
  });

  const live = health?.accounts === true;
  const closed = live && kind === "sign-up" && !health.sign_up_open;
  const c = copy[step];
  const error = (key: Field) =>
    errors[key] && <span role="alert" className="mt-1.5 block text-xs font-normal text-destructive">{errors[key]?.message}</span>;

  const submit = handleSubmit(async (values) => {
    if (!live) return setNotice(true);
    setProblem(null);
    const address = values.email.trim();
    try {
      if (step === "sign-in") {
        await accounts.signIn(address, values.password);
        window.location.replace("/dashboard");
      } else if (step === "sign-up") {
        await accounts.signUp(values.name, address, values.password);
        setStep("confirm");
      } else if (step === "confirm") {
        await accounts.confirm(address, values.code.trim());
        setStep("done");
      } else if (step === "forgot-password") {
        await accounts.forgot(address);
        resetField("password");
        setStep("reset");
      } else if (step === "reset") {
        await accounts.reset(address, values.code.trim(), values.password);
        setStep("done");
      }
    } catch (e) {
      setProblem(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    }
  });

  return (
    <div className="grid min-h-dvh lg:grid-cols-2">
      <div className="flex flex-col px-6 py-6">
        <Logo className="self-start" />
        <main className="m-auto w-full max-w-sm py-12">
          <h1 className="text-4xl text-maroon">{c.title}</h1>
          <p className="mt-3 text-muted-foreground">
            {step === "done" ? (kind === "sign-up" ? "Your email address is confirmed." : "Your new password is saved.") : c.text}
          </p>
          {closed ? (
            <p role="status" className="mt-8 flex gap-2 rounded-2xl bg-[#fff8eb] p-4 text-sm leading-relaxed text-[#704709]">
              <Info className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
              New accounts are by invitation on this server. Ask the person who runs it to add you.
            </p>
          ) : step === "done" ? (
            <Link href="/sign-in" className={cn(buttonVariants(), "mt-8 h-12 w-full rounded-full text-base")}>Sign in</Link>
          ) : (
            <form noValidate className="mt-8 space-y-5" onSubmit={submit}>
              {c.fields.includes("name") && (
                <label className="block text-sm font-medium">Your name
                  <input {...register("name")} autoComplete="name" className={input} aria-invalid={!!errors.name} />
                  {error("name")}
                </label>
              )}
              {c.fields.includes("email") && (
                <label className="block text-sm font-medium">Email
                  <input {...register("email")} type="email" autoComplete="email" className={input} aria-invalid={!!errors.email} />
                  {error("email")}
                </label>
              )}
              {c.fields.includes("code") && (
                <label className="block text-sm font-medium">Code from the email
                  <input {...register("code")} inputMode="numeric" autoComplete="one-time-code" className={input} aria-invalid={!!errors.code} />
                  {error("code")}
                </label>
              )}
              {c.fields.includes("password") && (
                <div>
                  <label className="block text-sm font-medium" htmlFor="password">{step === "reset" ? "New password" : "Password"}</label>
                  <div className="relative">
                    <input id="password" {...register("password")} type={show ? "text" : "password"} autoComplete={step === "sign-in" ? "current-password" : "new-password"} className={cn(input, "pr-12")} aria-invalid={!!errors.password} />
                    <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide password" : "Show password"} className="absolute bottom-0 right-0 grid size-12 place-items-center text-muted-foreground">
                      {show ? <EyeOff className="size-5" aria-hidden="true" /> : <Eye className="size-5" aria-hidden="true" />}
                    </button>
                  </div>
                  {error("password")}
                </div>
              )}
              {problem && <p role="alert" className="rounded-2xl bg-destructive/10 p-4 text-sm text-destructive">{problem}</p>}
              <Button type="submit" disabled={!health || isSubmitting} className="h-12 w-full rounded-full text-base">{c.submit}</Button>
              {!live && health && (
                notice ? (
                  <p role="status" className="flex gap-2 rounded-2xl bg-[#fff8eb] p-4 text-sm leading-relaxed text-[#704709]">
                    <Info className="mt-0.5 size-5 shrink-0" aria-hidden="true" />
                    Accounts aren’t switched on for this server, and nothing you typed was sent or saved.
                  </p>
                ) : (
                  <p className="text-center text-xs text-muted-foreground">Accounts aren’t switched on for this server. Use demo mode to look around.</p>
                )
              )}
              {!live && health && (
                <Link href="/dashboard" className={cn(buttonVariants({ variant: "outline" }), "h-12 w-full rounded-full bg-card text-base")}>Continue in demo mode</Link>
              )}
            </form>
          )}
          {step !== "done" && (
            <div className="mt-6 flex flex-wrap justify-between gap-2 text-sm">
              {kind === "sign-in" ? (
                <>
                  <Link className={link} href="/sign-up">Create an account</Link>
                  <Link className={link} href="/forgot-password">Forgot password?</Link>
                </>
              ) : (
                <Link className={link} href="/sign-in">Back to sign in</Link>
              )}
            </div>
          )}
        </main>
      </div>
      <aside className="relative hidden lg:block">
        <div className="absolute inset-0"><Cover art="halwa" title="Gajar ka halwa" sizes="50vw" /></div>
        <p className="absolute inset-x-8 bottom-8 rounded-3xl bg-maroon/95 p-7 font-heading text-2xl italic leading-snug text-ivory">
          Preserving generations of love, one recipe at a time.
        </p>
      </aside>
    </div>
  );
}
