"""Turns a model draft into a Recipe, keeping only what the recording supports.

Deterministic. This is where ids become timestamps, where spoken text is copied from the transcript,
and where any quantity or timer the evidence doesn't contain is removed. That includes measurements
written into the model's prose: see app/ai/measurements.py.
"""

import re
import unicodedata
from collections.abc import Sequence

from pydantic import ValidationError

from app.ai.errors import AiError
from app.ai.measurements import RELATIVE, STRICT, redact, unsupported
from app.ai.schemas import DraftIngredient, DraftRecipe, DraftStep, Observation
from app.media.alignment import Utterance
from app.models.api import RecipeOut
from app.models.recipe import Ingredient, QuantitySource, Recipe, Spoken, Step

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text).casefold()
    # Keep letters, combining marks (Devanagari vowel signs) and numbers; everything else separates words.
    kept = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text)
    return " ".join(kept.split())


def contains(evidence: str, quote: str) -> bool:
    """True if `quote` appears in `evidence` as whole words. "2 cup" is not in "12 cup"."""
    needle = _normalise(quote)
    return bool(needle) and f" {needle} " in f" {_normalise(evidence)} "


def _ingredient(draft: DraftIngredient, speech: dict[str, str], seen: dict[str, str]) -> Ingredient:
    quote = (draft.quantity_quote or "").strip()
    cited = [i for i in draft.utterance_ids if i in speech]
    source = QuantitySource.UNKNOWN
    if quote and draft.quantity_source == "spoken" and contains(" ".join(speech[i] for i in cited), quote):
        source = QuantitySource.SPOKEN
    elif quote and draft.quantity_source == "observed" and any(contains(seen.get(i, ""), quote) for i in cited):
        # A camera can count ladles. It cannot weigh anything, and "500 g" on a packet is not the amount used.
        if not unsupported(quote, "", RELATIVE):
            source = QuantitySource.OBSERVED
    known = source is not QuantitySource.UNKNOWN
    return Ingredient(
        name=redact(draft.name.strip(), " ".join(speech[i] for i in cited))[0],
        name_hi=draft.name_hi or None,
        quantity=quote if known else None,
        source=source,
        requires_confirmation=source is not QuantitySource.SPOKEN,
    )


def _note(text: str | None, evidence: str) -> str | None:
    """Optional commentary. If it leans on a measurement nobody gave, the whole note goes."""
    return text if text and not unsupported(text, evidence, STRICT) else None


def _step(order: int, draft: DraftStep, cited: list[Utterance], seen: dict[str, str]) -> Step:
    verbatim = " ".join(u.text for u in cited)
    devanagari = bool(_DEVANAGARI.search(verbatim))
    observed = " ".join(seen[u.id] for u in cited if seen.get(u.id))
    timed = draft.timer_minutes is not None and draft.timer_quote and contains(verbatim, draft.timer_quote)
    return Step(
        order=order,
        instruction=redact(draft.instruction.strip(), verbatim)[0],
        start_s=min(u.start_s for u in cited),
        end_s=max(u.end_s for u in cited),
        spoken=Spoken(
            # Whatever is in the original script is the transcript itself, never the model's rendering of it.
            hindi=verbatim if devanagari else "",
            hinglish=redact(draft.hinglish.strip(), verbatim)[0] if devanagari else verbatim,
            english=redact(draft.english.strip(), verbatim)[0],
        ),
        observed=redact(observed, verbatim, RELATIVE)[0] or None,
        inferred=_note(draft.inferred, verbatim),
        checkpoint=_note(draft.checkpoint, verbatim),
        tip=_note(draft.tip, verbatim),
        timer_minutes=draft.timer_minutes if timed else None,
    )


def build_recipe(
    existing: RecipeOut, draft: DraftRecipe, utterances: Sequence[Utterance], observations: Sequence[Observation]
) -> Recipe:
    if not draft.is_cooking:
        raise AiError("not_cooking", "This doesn’t appear to be a recording of someone cooking, so no recipe was written.")

    by_id = {u.id: u for u in utterances}
    speech = {u.id: u.text for u in utterances}
    seen = {o.utterance_id: o.visible for o in observations if o.visible}

    grounded = []
    for step in draft.steps:
        cited = sorted({i: by_id[i] for i in step.utterance_ids if i in by_id}.values(), key=lambda u: u.start_s)
        if cited:  # a step that cites nothing real has no evidence and is dropped
            grounded.append((cited[0].start_s, step, cited))
    grounded.sort(key=lambda item: item[0])

    ingredients: dict[str, Ingredient] = {}
    for item in draft.ingredients:
        if not item.name.strip() or not any(i in by_id for i in item.utterance_ids):
            continue
        ingredients.setdefault(_normalise(item.name), _ingredient(item, speech, seen))

    if not grounded or not ingredients:
        raise AiError(
            "no_recipe_found",
            "We couldn’t find ingredients and steps that the recording supports. A clearer recording, "
            "with the cook talking through what they do, usually helps.",
        )
    try:
        return Recipe(
            id=existing.id,
            title=existing.title,
            title_hi=draft.title_hi or None,
            is_demo=False,
            cook=existing.cook,
            cuisine=existing.cuisine,
            language=existing.language,
            art=existing.art,
            summary=redact(draft.summary.strip(), " ".join(speech.values()))[0],
            family_story=existing.family_story,
            ingredients=list(ingredients.values()),
            steps=[_step(n, step, cited, seen) for n, (_, step, cited) in enumerate(grounded, start=1)],
            interpretations=[],  # added by the pipeline from the Andaaz Engine's readings
        )
    except ValidationError as exc:
        raise AiError("model_output_invalid", "The generated recipe didn’t pass validation. You can retry.") from exc
