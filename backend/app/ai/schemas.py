"""What the foundation model is allowed to return.

Deliberately narrow: there are no timestamp fields and no verbatim-speech fields. The model points at
evidence by id, and app/ai/grounding.py resolves those ids to times and text from the real recording.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Observation(BaseModel):
    utterance_id: str = Field(description="The id of the moment these frames belong to, e.g. u003")
    visible: str | None = Field(
        description="One or two plain English sentences describing only what is visible in this moment's frames. "
        "null if the frames show nothing relevant to cooking or are too unclear to describe."
    )


class Observations(BaseModel):
    observations: list[Observation]


class DraftIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=120, description="Ingredient name in English")
    name_hi: str | None = Field(default=None, max_length=120, description="Ingredient name in Devanagari, if known")
    utterance_ids: list[str] = Field(description="Moments where this ingredient is mentioned or visible")
    quantity_source: Literal["spoken", "observed", "unknown"] = Field(
        description="spoken: the cook says the amount. observed: an observation states the amount. "
        "unknown: anything else, including vague amounts you would have to interpret."
    )
    quantity_quote: str | None = Field(
        default=None, max_length=120,
        description="The amount, copied character for character from the cited speech or observation. null if unknown.",
    )


class DraftStep(BaseModel):
    instruction: str = Field(min_length=1, max_length=500, description="The step as a clear English instruction")
    utterance_ids: list[str] = Field(min_length=1, description="The moments this step comes from")
    hinglish: str = Field(max_length=1500, description="The cited speech written in Latin script, without adding or removing words")
    english: str = Field(max_length=1500, description="A faithful English translation of the cited speech")
    inferred: str | None = Field(default=None, max_length=400, description="Anything you concluded that was neither said nor seen. Usually null.")
    checkpoint: str | None = Field(default=None, max_length=300, description="How it should look before moving on, only if said or seen")
    tip: str | None = Field(default=None, max_length=300, description="Advice the cook gave, only if said")
    timer_quote: str | None = Field(
        default=None, max_length=120,
        description="The words in which the cook states a duration for this step, copied character for character. null otherwise.",
    )
    timer_minutes: int | None = Field(default=None, ge=1, le=600, description="That duration in minutes. null unless timer_quote is set.")


class DraftRecipe(BaseModel):
    is_cooking: bool = Field(description="false if the recording does not show or describe someone preparing food or drink")
    summary: str = Field(max_length=400, description="One or two sentences on what is being made")
    title_hi: str | None = Field(default=None, max_length=120, description="The dish name in Devanagari, if it is clear")
    ingredients: list[DraftIngredient] = Field(max_length=60)
    steps: list[DraftStep] = Field(max_length=60)


class WordsReading(BaseModel):
    """A reading of one vague moment from the transcript alone. There is no field for an amount."""

    moment_id: str = Field(description="The id of the moment, e.g. m02")
    ingredient: str | None = Field(default=None, description="The ingredient the phrase is about, copied exactly from ingredients_in_this_recipe. null if unclear.")
    translation_en: str = Field(max_length=500, description="A faithful English translation of `said`")
    understanding: str = Field(max_length=400, description="One or two sentences: what can be understood from these words, and what cannot")


class WordsReadings(BaseModel):
    readings: list[WordsReading]


class VisualReading(BaseModel):
    """A reading of one vague moment from the same words plus three frames."""

    moment_id: str = Field(description="The id of the moment, e.g. m02")
    ingredient: str | None = Field(default=None, description="The ingredient the phrase is about, copied exactly from ingredients_in_this_recipe. null if unclear.")
    seen: list[str] = Field(max_length=6, description="Short statements of what the frames show that bears on the phrase. Empty if nothing does.")
    frames_used: list[int] = Field(max_length=3, description="Which frames support `seen`: 1 before, 2 as it is said, 3 after")
    answer: str | None = Field(
        default=None, max_length=160,
        description="What the phrase turned out to mean, described relative to what is visible, e.g. 'one heaped scoop from a small steel spoon' "
        "or 'until the onions are dark brown'. Never grams, millilitres, cups, teaspoons or tablespoons. null if the frames don't show it.",
    )
    understanding: str = Field(max_length=500, description="One or two sentences explaining the reading and what remains uncertain")
    question: str = Field(max_length=240, description="The single question to ask the family that would settle this moment")
    confidence: Literal["low", "medium", "high"]


class VisualReadings(BaseModel):
    readings: list[VisualReading]
