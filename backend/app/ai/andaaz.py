"""The Andaaz Engine: what did the cook mean by "thoda sa"?

For each vague moment found by phrases.detect, the model is asked twice. Both calls get the same text,
byte for byte. Only the second also gets frames from the video. The difference between the two answers
is therefore the contribution of the video, which is what the interface shows side by side.

This module builds the shared text, picks the frame times, and turns the two answers into
Interpretations after checking them.
"""

import json
from collections.abc import Sequence

from pydantic import BaseModel

from app.ai.measurements import RELATIVE, STRICT, redact, unsupported
from app.ai.phrases import Moment
from app.ai.schemas import VisualReading, WordsReading
from app.media.alignment import Utterance
from app.models.recipe import Confidence, Interpretation, MomentKind, Recipe, TranscriptReading

FRAMES_PER_MOMENT = 3
FRAME_LABELS = ("before", "as it is said", "after")
BEFORE_S = 2.0
AFTER_S = 2.5


class Window(BaseModel):
    start_s: float
    end_s: float
    frame_times: list[float]


def window_for(moment: Moment, scene_starts: Sequence[float], duration_s: float) -> Window:
    """The stretch of video that can explain this moment, and three times to look at. Never crosses a scene cut."""
    last = max(0.0, duration_s - 0.1)
    said = min(moment.start_s, last)
    cut_before = max((c for c in scene_starts if c <= said), default=0.0)
    cut_after = min((c for c in scene_starts if c > said), default=duration_s)
    low, high = cut_before, max(said, min(last, cut_after - 0.1))
    start = max(low, moment.start_s - BEFORE_S)
    end = min(high, moment.end_s + AFTER_S)
    if end <= start:
        end = start + 0.1
    middle = min(end, (moment.start_s + moment.end_s) / 2)
    return Window(start_s=start, end_s=end, frame_times=[start, max(start, middle), end])


class MomentEvidence(BaseModel):
    moment: Moment
    window: Window
    frame_ids: list[str]


def shared_text(batch: Sequence[Moment], utterances: Sequence[Utterance], ingredients: Sequence[str]) -> str:
    """Everything both calls are told. Contains no observations and nothing else derived from the picture."""
    position = {u.id: n for n, u in enumerate(utterances)}

    def sentence(n: int) -> str | None:
        return utterances[n].text if 0 <= n < len(utterances) else None

    moments = [{
        "id": m.id,
        "kind": m.kind.value,
        "phrase": m.phrase,
        "said_before": sentence(position[m.utterance_id] - 1),
        "said": sentence(position[m.utterance_id]),
        "said_after": sentence(position[m.utterance_id] + 1),
    } for m in batch]
    return json.dumps({"ingredients_in_this_recipe": list(ingredients), "moments": moments}, ensure_ascii=False, indent=1)


def _match_ingredient(candidates: Sequence[str | None], names: Sequence[str]) -> str | None:
    by_key = {name.casefold(): name for name in names}
    for candidate in candidates:
        if candidate and candidate.strip().casefold() in by_key:
            return by_key[candidate.strip().casefold()]
    return None


def build_interpretations(
    evidence: Sequence[MomentEvidence],
    words: Sequence[WordsReading],
    video: Sequence[VisualReading],
    recipe: Recipe,
    utterances: Sequence[Utterance],
) -> list[Interpretation]:
    spoken = {u.id: u.text for u in utterances}
    # First answer per moment wins. Answers for moments that don't exist are never looked at.
    words_by = {r.moment_id: r for r in reversed(words)}
    video_by = {r.moment_id: r for r in reversed(video)}
    names = [i.name for i in recipe.ingredients]

    out = []
    for item in evidence:
        moment = item.moment
        said = spoken[moment.utterance_id]
        text_reading = words_by.get(moment.id)
        visual = video_by.get(moment.id) if item.frame_ids else None
        withheld = 0

        def checked(text: str | None, allow: frozenset[str] = STRICT, said: str = said) -> str:
            nonlocal withheld
            clean, removed = redact((text or "").strip(), said, allow)
            withheld += removed
            return clean

        translation = checked(text_reading.translation_en) if text_reading else ""
        words_only = checked(text_reading.understanding) if text_reading else ""

        seen: list[str] = []
        understood = ""
        answer: str | None = None
        confidence = Confidence.LOW
        if visual:
            seen = [line for line in (checked(s, RELATIVE) for s in visual.seen) if line]
            understood = checked(visual.understanding, RELATIVE)
            answer = (visual.answer or "").strip() or None
            if answer and unsupported(answer, said, RELATIVE):
                # An answer that leans on an invented unit is not repaired. It is not shown at all.
                withheld += 1
                answer = None
            cited = {n for n in visual.frames_used if 1 <= n <= len(item.frame_ids)}
            if not cited or not seen:
                answer = None  # nothing it can point at
            if answer:
                confidence = Confidence(visual.confidence)
                if confidence is Confidence.HIGH and len(cited) < 2:
                    confidence = Confidence.MEDIUM

        if not understood:
            understood = (
                "The video didn’t give a usable reading of this moment."
                if item.frame_ids else
                "No frames could be taken for this moment, so nothing was read from the video."
            )

        ingredient = None
        if moment.kind is MomentKind.QUANTITY:
            ingredient = _match_ingredient(
                [visual.ingredient if visual else None, text_reading.ingredient if text_reading else None], names
            )
        fallback = "How much does your family use here?" if moment.kind is MomentKind.QUANTITY else "What should it look like at this point?"
        question = fallback
        if visual and visual.question.strip():
            if unsupported(visual.question, said, STRICT):
                withheld += 1  # "Is it about 100 grams?" would plant the number it isn't allowed to state
            else:
                question = visual.question.strip()
        timestamp = min(max(moment.start_s, item.window.start_s), item.window.end_s)

        out.append(Interpretation(
            id=moment.id,
            kind=moment.kind,
            phrase=moment.phrase,
            step_order=next((s.order for s in recipe.steps if s.start_s <= timestamp <= s.end_s), None),
            ingredient_names=[ingredient] if ingredient else [],
            ingredient=ingredient or moment.phrase,
            original_instruction=said,
            original_hindi="",
            translation_en=translation,
            timestamp=timestamp,
            window_start=item.window.start_s,
            window_end=item.window.end_s,
            estimated_quantity=answer,
            confidence=confidence,
            requires_confirmation=True,
            evidence=seen,
            reasoning_summary=understood,
            evidence_frames=item.frame_ids,
            transcript_only=TranscriptReading(understanding=words_only) if words_only else None,
            question=question,
            measurement_withheld=withheld > 0,
        ))
    return out
