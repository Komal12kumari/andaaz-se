"use client";

import { Play, Search, Send, Sparkles } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useHealth } from "@/hooks/use-recipes";
import { formatTimestamp } from "@/lib/format";
import { recipes } from "@/services/recipes";
import type { ChatAnswer, Recipe, Step } from "@/types/recipe";

type Message = { id: number; question: string; answer: ChatAnswer };

function suggestionsFor(recipe: Recipe) {
  const first = recipe.interpretations.find((i) => i.ingredient_names.length > 0);
  return [
    first && `How much ${first.ingredient.toLowerCase()} should I add?`,
    "How do I know it’s ready?",
    `What did ${recipe.cook.relation} say first?`,
    "Can I make it in a pressure cooker?",
  ].filter((s): s is string => Boolean(s));
}

export function AssistantSheet({ recipe, open, onOpenChange, onReplay }: {
  recipe: Recipe;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onReplay: (step: Step) => void;
}) {
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const { data: health } = useHealth();
  const ai = health?.ai_processing_available;

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [messages]);

  async function ask(question: string) {
    const q = question.trim();
    if (!q || pending) return;
    setPending(true);
    setError(null);
    setDraft(q);
    try {
      const answer = await recipes.ask(recipe.id, q);
      setMessages((m) => [...m, { id: m.length, question: q, answer }]);
      setDraft("");
    } catch (e) {
      // The question stays in the box so it can be sent again.
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setPending(false);
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full! gap-0 sm:max-w-md!">
        <SheetHeader className="border-b p-5">
          <SheetTitle className="pr-8 text-2xl text-maroon">Ask about this recipe</SheetTitle>
          <SheetDescription className="flex gap-2 rounded-xl bg-[#fff8eb] p-3 text-xs leading-relaxed text-[#704709]">
            {ai ? <Sparkles className="mt-0.5 size-4 shrink-0" aria-hidden="true" /> : <Search className="mt-0.5 size-4 shrink-0" aria-hidden="true" />}
            {ai === undefined
              ? "Connecting…"
              : ai
                ? `An AI answers from this recipe only. Your question and the recipe’s text are sent to ${health?.mode === "free" ? "Google Gemini" : "Amazon Bedrock"}. It can be wrong, so check the steps it cites.`
                : "This searches the recipe’s text on your Virasat server. No AI model is connected, because AI processing is switched off."}
          </SheetDescription>
        </SheetHeader>

        <div className="min-h-0 flex-1 space-y-6 overflow-y-auto p-5" aria-live="polite" data-testid="assistant-messages">
          {messages.length === 0 && (
            <div>
              <p className="text-sm text-muted-foreground">Try one of these:</p>
              <div className="mt-3 grid gap-2">
                {suggestionsFor(recipe).map((s) => (
                  <button key={s} type="button" disabled={pending} onClick={() => void ask(s)}
                    className="min-h-11 rounded-2xl border bg-card px-4 py-2 text-left text-sm text-charcoal transition-colors hover:border-terracotta">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) => (
            <div key={m.id} className="space-y-3">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-maroon px-4 py-2.5 text-sm text-white">{m.question}</p>
              <div className="max-w-[94%] space-y-3 rounded-2xl rounded-bl-md bg-sand p-4 text-sm text-charcoal">
                <p className="leading-relaxed">{m.answer.text}</p>
                {recipe.steps.filter((step) => m.answer.step_orders.includes(step.order)).map((step) => (
                  <div key={step.order} className="rounded-xl bg-card p-3">
                    {step.spoken.hindi ? (
                      <p lang="hi" className="font-hindi text-maroon">“{step.spoken.hindi}”</p>
                    ) : (
                      <p className="text-maroon">“{step.spoken.hinglish}”</p>
                    )}
                    <p className="mt-1 text-xs text-muted-foreground">{step.spoken.english}</p>
                    <button type="button" onClick={() => onReplay(step)}
                      className="mt-2 inline-flex min-h-10 items-center gap-2 rounded-full border px-3 text-xs font-medium text-terracotta-deep hover:border-terracotta">
                      <Play className="size-3.5" aria-hidden="true" />
                      Step {step.order} at <span className="tabular-nums">{formatTimestamp(step.start_s)}</span>
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ))}
          {pending && <p className="text-sm text-muted-foreground">{ai ? "Reading the recipe…" : "Searching…"}</p>}
          {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
          <div ref={end} />
        </div>

        <form className="flex gap-2 border-t p-4" onSubmit={(e) => { e.preventDefault(); void ask(draft); }}>
          <input value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={300}
            aria-label="Your question" placeholder="Ask about an ingredient or a step"
            className="h-12 min-w-0 flex-1 rounded-full border border-input bg-card px-4 text-base" />
          <Button type="submit" size="icon-lg" className="size-12 rounded-full" disabled={!draft.trim() || pending} aria-label="Send question">
            <Send aria-hidden="true" />
          </Button>
        </form>
      </SheetContent>
    </Sheet>
  );
}
