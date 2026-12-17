"""Recipe contract shared by demo data now and AI output in later phases."""

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class QuantitySource(StrEnum):
    SPOKEN = "spoken"
    OBSERVED = "observed"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


class MomentKind(StrEnum):
    QUANTITY = "quantity"  # "thoda sa", "itna", "ek mutthi"
    CUE = "cue"  # "jab aisa ho jaye": how something should look


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Cook(StrictModel):
    name: str = Field(min_length=1)
    relation: str = Field(min_length=1)


class Ingredient(StrictModel):
    name: str = Field(min_length=1)
    name_hi: str | None = None
    quantity: str | None
    source: QuantitySource
    requires_confirmation: bool

    @model_validator(mode="after")
    def unknown_means_null(self) -> Self:
        if (self.source is QuantitySource.UNKNOWN) != (self.quantity is None):
            raise ValueError("quantity must be null if and only if source is 'unknown'")
        if self.source in (QuantitySource.INFERRED, QuantitySource.UNKNOWN) and not self.requires_confirmation:
            raise ValueError("inferred or unknown quantities must require confirmation")
        return self


class Spoken(StrictModel):
    hinglish: str
    hindi: str
    english: str


class Step(StrictModel):
    order: int = Field(ge=1)
    instruction: str = Field(min_length=1)
    start_s: float = Field(ge=0)
    end_s: float = Field(gt=0)
    spoken: Spoken
    observed: str | None = None
    inferred: str | None = None
    checkpoint: str | None = None
    tip: str | None = None
    timer_minutes: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def valid_range(self) -> Self:
        if self.end_s <= self.start_s:
            raise ValueError("end_s must be after start_s")
        return self


class TranscriptReading(StrictModel):
    """What the model made of the same words without the video. Deliberately has no quantity field."""

    understanding: str = Field(min_length=1)


class Interpretation(StrictModel):
    id: str = Field(min_length=1)
    kind: MomentKind = MomentKind.QUANTITY
    # The vague words themselves, as heard.
    phrase: str = ""
    step_order: int | None = Field(default=None, ge=1)
    # Ingredients whose quantity a family confirmation applies to.
    ingredient_names: list[str] = []
    ingredient: str
    original_instruction: str
    original_hindi: str
    translation_en: str
    timestamp: float = Field(ge=0)
    window_start: float = Field(ge=0)
    window_end: float = Field(gt=0)
    estimated_quantity: str | None
    confidence: Confidence
    requires_confirmation: bool
    # What is visible. Empty when the video showed nothing usable.
    evidence: list[str]
    reasoning_summary: str = Field(min_length=1)
    evidence_frames: list[str]
    transcript_only: TranscriptReading | None = None
    question: str | None = None
    # True if the model proposed an amount, time or temperature that the recording doesn't support.
    measurement_withheld: bool = False

    @model_validator(mode="after")
    def timestamp_in_window(self) -> Self:
        if not self.window_start <= self.timestamp <= self.window_end:
            raise ValueError("timestamp must fall inside the evidence window")
        if self.kind is MomentKind.CUE and self.ingredient_names:
            raise ValueError("a visual cue is not the quantity of an ingredient")
        return self


class Recipe(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9-]+$")
    title: str = Field(min_length=1)
    title_hi: str | None = None
    is_demo: bool
    cook: Cook
    cuisine: str
    language: str
    art: str
    summary: str
    family_story: str | None = None
    prep_minutes: int | None = Field(default=None, ge=0)
    cook_minutes: int | None = Field(default=None, ge=0)
    servings: int | None = Field(default=None, gt=0)
    ingredients: list[Ingredient] = Field(min_length=1)
    steps: list[Step] = Field(min_length=1)
    interpretations: list[Interpretation]

    @model_validator(mode="after")
    def consistent_references(self) -> Self:
        orders = [s.order for s in self.steps]
        if orders != list(range(1, len(orders) + 1)):
            raise ValueError("steps must be numbered 1..n in order")
        steps = {s.order: s for s in self.steps}
        ids = [i.id for i in self.interpretations]
        if len(ids) != len(set(ids)):
            raise ValueError("interpretation ids must be unique")
        known = {i.name for i in self.ingredients}
        for item in self.interpretations:
            missing = set(item.ingredient_names) - known
            if missing:
                raise ValueError(f"interpretation '{item.id}' references unknown ingredients {sorted(missing)}")
            if item.step_order is None:
                continue
            step = steps.get(item.step_order)
            if step is None:
                raise ValueError(f"interpretation '{item.id}' references missing step {item.step_order}")
            if not step.start_s <= item.timestamp <= step.end_s:
                raise ValueError(f"interpretation '{item.id}' timestamp is outside step {item.step_order}")
        return self
