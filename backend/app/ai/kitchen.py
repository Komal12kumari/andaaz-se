"""The two things a cook can ask the model for while cooking: an answer about the recipe, and a look at their pan.

Both are grounded in one recipe. What comes back is checked here before anyone sees it: step citations must
exist, amounts and times must have been said or recorded by the family, and a photo is never grounds for
calling food safe to eat.
"""

import json
import re
import struct
from collections.abc import Sequence
from typing import Literal, Protocol

import cv2
import numpy as np
from pydantic import BaseModel, Field

from app.ai.measurements import STRICT, redact
from app.core.errors import Invalid, UnsupportedMedia
from app.models.api import ChatOut, CompareOut, DecisionStatus, RecipeOut
from app.models.recipe import QuantitySource, Step


class RecipeAnswer(BaseModel):
    answered: bool = Field(description="false if the recipe does not contain the answer")
    answer: str = Field(max_length=900, description="At most four short sentences, in the language the question was asked in")
    step_orders: list[int] = Field(max_length=6, description="The `order` of every step the answer relies on")


class PanComparison(BaseModel):
    verdict: Literal["looks_similar", "looks_different", "cannot_tell"] = Field(
        description="cannot_tell if the photo is unclear, isn't food, or the reference doesn't show the food"
    )
    similar: list[str] = Field(max_length=4, description="Short statements of what matches: colour, texture, how much liquid is left")
    different: list[str] = Field(max_length=4, description="Short statements of what differs")
    suggestion: str | None = Field(default=None, max_length=300, description="One thing to try or watch for next, based on the step. null if none.")


class KitchenModel(Protocol):
    def answer_question(self, text: str) -> RecipeAnswer: ...
    def compare_photos(self, text: str, reference: bytes, photo: bytes) -> PanComparison: ...


NOT_IN_RECIPE = "That isn’t something this recipe or its video covers, so I don’t want to guess. It might be one to ask the family."


def _family_values(recipe: RecipeOut) -> list[str]:
    return [d.value for d in recipe.decisions.values() if d.value and d.status is not DecisionStatus.UNKNOWN]


def question_text(recipe: RecipeOut, question: str) -> str:
    moments = []
    for item in recipe.interpretations:
        decision = recipe.decisions.get(item.id)
        moments.append({
            "step": item.step_order, "phrase": item.phrase, "about": item.ingredient, "said": item.original_instruction,
            "seen_in_video": item.evidence, "ai_reading_unconfirmed": item.estimated_quantity,
            "family_answer": decision.model_dump(mode="json") if decision else None,
        })
    document = {
        "title": recipe.title, "cook": recipe.cook.model_dump(),
        "ingredients": [i.model_dump(mode="json") for i in recipe.ingredients],
        "steps": [s.model_dump(mode="json", exclude_none=True) for s in recipe.steps],
        "vague_moments": moments,
    }
    return json.dumps({"recipe": document, "question": question}, ensure_ascii=False, indent=1)


def _said(recipe: RecipeOut) -> str:
    """Everything that can support a measurement in an answer. Model-written fields are deliberately absent."""
    parts = []
    for step in recipe.steps:
        parts += [step.spoken.hindi, step.spoken.hinglish] if not step.spoken.hindi else [step.spoken.hindi]
        if step.timer_minutes:
            parts.append(f"{step.timer_minutes} minutes")
    parts += [i.quantity for i in recipe.ingredients if i.quantity and i.source is QuantitySource.SPOKEN]
    parts += [i.original_instruction for i in recipe.interpretations]
    parts += _family_values(recipe)
    # Separated so that the end of one value and the start of the next can't combine into a measurement.
    return " | ".join(p for p in parts if p)


_SAFETY_CLAIM = re.compile(
    r"safe (?:to eat|to serve|now)|is safe\b|cooked through|fully cooked|properly cooked|ready to eat|no longer raw|food[- ]safe",
    re.IGNORECASE,
)


def _without_safety_claims(text: str) -> str:
    sentences = re.split(r"(?<=[.!?।])\s+", text.strip())
    return " ".join(s for s in sentences if s and not _SAFETY_CLAIM.search(s))


def checked_answer(recipe: RecipeOut, reply: RecipeAnswer) -> ChatOut:
    valid = {s.order for s in recipe.steps}
    orders = sorted({n for n in reply.step_orders if n in valid})
    text = _without_safety_claims(reply.answer)
    if not reply.answered or not text:
        return ChatOut(text=NOT_IN_RECIPE, step_orders=[], engine="bedrock")
    text, _ = redact(text, _said(recipe), STRICT)
    return ChatOut(text=text, step_orders=orders, engine="bedrock")


def comparison_text(recipe: RecipeOut, step: Step) -> str:
    return json.dumps({
        "dish": recipe.title,
        "step": {
            "instruction": step.instruction, "said": step.spoken.hindi or step.spoken.hinglish,
            "seen_in_video": step.observed, "look_for": step.checkpoint,
        },
    }, ensure_ascii=False, indent=1)


def checked_comparison(recipe: RecipeOut, step: Step, reply: PanComparison) -> CompareOut:
    said = _said(recipe)

    def clean(text: str | None) -> str:
        return redact(_without_safety_claims(text or ""), said, STRICT)[0]

    if reply.verdict == "cannot_tell":
        return CompareOut(verdict="cannot_tell", similar=[], different=[], suggestion=clean(reply.suggestion) or None)
    return CompareOut(
        verdict=reply.verdict,
        similar=[t for t in map(clean, reply.similar) if t],
        different=[t for t in map(clean, reply.different) if t],
        suggestion=clean(reply.suggestion) or None,
    )


# --- photos from the browser

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PHOTO_PIXELS = 4096 * 4096
SEND_LONG_EDGE = 1024


def _jpeg_size(data: bytes) -> tuple[int, int] | None:
    """Width and height from the JPEG header, without decoding any pixels."""
    if not data.startswith(b"\xff\xd8"):
        return None
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            return None
        marker = data[i + 1]
        if marker == 0xFF:
            i += 1
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            height, width = struct.unpack(">HH", data[i + 5 : i + 9])
            return width, height
        elif marker == 0x01 or 0xD0 <= marker <= 0xD8:
            i += 2
        else:
            (length,) = struct.unpack(">H", data[i + 2 : i + 4])
            if length < 2:
                return None
            i += 2 + length
    return None


def safe_jpeg(data: bytes) -> bytes:
    """A fresh JPEG made from the pixels of `data`. Nothing else from the upload survives, including EXIF location."""
    size = _jpeg_size(data)
    if size is None:
        raise UnsupportedMedia("That doesn’t look like a JPEG photo.")
    width, height = size
    if not width or not height or width * height > MAX_PHOTO_PIXELS:
        raise Invalid("That photo’s dimensions are too large.", code="photo_too_large")
    image = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise UnsupportedMedia("That photo couldn’t be read.")
    scale = SEND_LONG_EDGE / max(image.shape[:2])
    if scale < 1:
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise UnsupportedMedia("That photo couldn’t be read.")
    return encoded.tobytes()


def reference_frame_id(frames: Sequence[tuple[str, float]], step: Step) -> str | None:
    """The last frame from inside the step, which is closest to how it should look when the step is done."""
    inside = [(t, frame_id) for frame_id, t in frames if step.start_s - 0.5 <= t <= step.end_s + 2]
    return max(inside)[1] if inside else None
