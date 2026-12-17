"""Answers questions about one recipe. Phase 7 adds a Bedrock-backed implementation."""

import re
import unicodedata
from typing import Protocol

from app.ai.kitchen import KitchenModel, checked_answer, question_text
from app.models.api import ChatOut, DecisionStatus, RecipeOut
from app.models.recipe import Ingredient, QuantitySource


class RecipeAssistant(Protocol):
    def answer(self, recipe: RecipeOut, question: str) -> ChatOut:
        """Called only for recipes that have steps."""
        ...


# Hinglish and Hindi terms people are likely to type, mapped to the English used in recipes.
ALIASES = {
    "doodh": "milk", "दूध": "milk", "घी": "ghee", "cheeni": "sugar", "chini": "sugar", "चीनी": "sugar",
    "gajar": "carrot", "गाजर": "carrot", "kaju": "cashew", "काजू": "cashew", "badam": "almond", "बादाम": "almond",
    "elaichi": "cardamom", "इलायची": "cardamom", "paani": "water", "pani": "water",
    "adrak": "ginger", "patti": "tea", "namak": "salt", "kesar": "saffron",
}
STOPWORDS = set(
    "a an the i it is its do does did how much many should add what when why can could would to in of on for and or "
    "my me you say said about know make be with this that look like use using used need ka ki ke hai kya kitna".split()
)
QUALIFIERS = {
    QuantitySource.SPOKEN: "as spoken",
    QuantitySource.OBSERVED: "as seen on camera",
    QuantitySource.INFERRED: "an estimate, not yet confirmed",
}


def tokens(question: str) -> list[str]:
    # Keep letters and combining marks: Devanagari vowel signs are marks.
    cleaned = "".join(ch if unicodedata.category(ch)[0] in "LM" else " " for ch in question.lower())
    words = []
    for word in cleaned.split():
        if word in STOPWORDS:
            continue
        word = ALIASES.get(word) or (word[:-1] if len(word) > 3 and word.endswith("s") else word)
        if len(word) > 2:
            words.append(word)
    return words


def _describe(recipe: RecipeOut, ingredient: Ingredient) -> str:
    for item in recipe.interpretations:
        decision = recipe.decisions.get(item.id)
        if decision and decision.status is not DecisionStatus.UNKNOWN and ingredient.name in item.ingredient_names:
            return f"{ingredient.name}: your family recorded “{decision.value}”."
    if ingredient.quantity is None:
        return f"{ingredient.name}: the recording doesn’t establish a quantity."
    return f"{ingredient.name}: {ingredient.quantity} ({QUALIFIERS[ingredient.source]})."


class LocalSearchAssistant:
    """Deterministic lookup over the recipe. It only quotes the recipe; it never generates cooking advice."""

    engine = "local-search"

    def _out(self, text: str, orders: list[int]) -> ChatOut:
        return ChatOut(text=text, step_orders=orders, engine=self.engine)

    def answer(self, recipe: RecipeOut, question: str) -> ChatOut:
        q = question.lower()
        first, last = recipe.steps[0], recipe.steps[-1]

        if re.search(r"\b(ready|done|ban gaya)\b", q):
            cue = last.checkpoint or last.instruction
            return self._out(
                f"The recipe’s final cue is: {cue} A visual cue can’t confirm food safety or internal temperature.",
                [last.order],
            )
        if re.search(r"\b(first|start|begin|pehle)\b", q):
            return self._out(f"It begins with: {first.instruction}", [first.order])

        words = tokens(question)
        matched = [i for i in recipe.ingredients if any(w in i.name.lower() for w in words)]
        if matched and re.search(r"\b(how much|how many|quantity|kitna)\b", q):
            names = {i.name for i in matched}
            orders = sorted({x.step_order for x in recipe.interpretations if x.step_order is not None and names & set(x.ingredient_names)})
            return self._out(" ".join(_describe(recipe, i) for i in matched), orders)

        scored = []
        for step in recipe.steps:
            fields = [step.instruction, step.spoken.hinglish, step.spoken.hindi, step.spoken.english,
                      step.observed, step.checkpoint, step.tip]
            haystack = " ".join(f for f in fields if f).lower()
            score = sum(w in haystack for w in words)
            if score:
                scored.append((-score, step.order))
        orders = [order for _, order in sorted(scored)[:2]]
        if not orders:
            return self._out(
                "I couldn’t find anything about that in this recipe, and I won’t make something up. "
                "This preview only searches what is in the recipe.",
                [],
            )
        text = "This part of the recipe mentions it:" if len(orders) == 1 else "These parts of the recipe mention it:"
        return self._out(text, orders)


class ModelAssistant:
    """Answers from the recipe with a model. A failure is an error; it never falls back to the text search."""

    def __init__(self, model: KitchenModel, engine: str = "bedrock"):
        self.model = model
        self.engine = engine

    def answer(self, recipe: RecipeOut, question: str) -> ChatOut:
        answer = checked_answer(recipe, self.model.answer_question(question_text(recipe, question)))
        return answer.model_copy(update={"engine": self.engine})
