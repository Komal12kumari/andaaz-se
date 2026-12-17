"""Request and response schemas for the HTTP API. The recipe contract itself lives in recipe.py."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.recipe import Cook, Ingredient, Interpretation, Step

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- sessions


class SessionOut(BaseModel):
    token: str


# --- recipes


class RecipeStatus(StrEnum):
    DRAFT = "draft"  # video saved, no generated recipe yet
    READY = "ready"


class DecisionStatus(StrEnum):
    CONFIRMED = "confirmed"
    CORRECTED = "corrected"
    UNKNOWN = "unknown"


class DecisionOut(BaseModel):
    status: DecisionStatus
    value: str | None = None


class RecipeOut(BaseModel):
    id: str
    status: RecipeStatus
    title: str
    title_hi: str | None = None
    is_demo: bool
    cook: Cook
    cuisine: str
    language: str
    art: str
    summary: str
    family_story: str | None = None
    prep_minutes: int | None = None
    cook_minutes: int | None = None
    servings: int | None = None
    ingredients: list[Ingredient]
    steps: list[Step]
    interpretations: list[Interpretation]
    favorite: bool
    decisions: dict[str, DecisionOut]
    checked: list[str]
    has_video: bool
    # Where this person got to in guided cooking. null when they aren't partway through.
    cooking_step: int | None = None
    created_at: datetime
    deleted_at: datetime | None


class RecipeCreate(RequestModel):
    upload_id: str
    title: Name
    cook_name: Name
    cook_relation: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    language: Literal["Hinglish", "Hindi", "English"]
    cuisine: Name
    family_story: Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)] = ""
    consent: Literal[True]


class RecipePatch(RequestModel):
    title: Name | None = None
    summary: Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)] | None = None
    family_story: Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)] | None = None
    deleted: Literal[False] | None = Field(default=None, description="Send false to restore a deleted recipe.")

    @model_validator(mode="after")
    def something_to_do(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("at least one field is required")
        if any(getattr(self, f) is None for f in self.model_fields_set):
            raise ValueError("fields cannot be null")
        return self


class FavoriteIn(RequestModel):
    favorite: bool


class ChecklistIn(RequestModel):
    """Tick or untick one ingredient, or clear the whole list."""

    ingredient: str | None = None
    checked: bool | None = None
    clear: bool = False

    @model_validator(mode="after")
    def one_operation(self) -> Self:
        single = self.ingredient is not None and self.checked is not None
        empty = self.ingredient is None and self.checked is None
        if not ((single and not self.clear) or (empty and self.clear)):
            raise ValueError("send either ingredient and checked, or clear: true")
        return self


class ConfirmMeasurementIn(RequestModel):
    interpretation_id: str
    # null removes the family's decision.
    status: DecisionStatus | None
    value: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)] | None = None

    @model_validator(mode="after")
    def value_only_for_corrections(self) -> Self:
        if (self.status is DecisionStatus.CORRECTED) != (self.value is not None):
            raise ValueError("value is required for 'corrected' and not accepted otherwise")
        return self


class ChatIn(RequestModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]


class ChatOut(BaseModel):
    text: str
    step_orders: list[int]
    engine: str


class CompareOut(BaseModel):
    verdict: Literal["looks_similar", "looks_different", "cannot_tell"]
    similar: list[str]
    different: list[str]
    suggestion: str | None


class CookingIn(RequestModel):
    # null clears the saved place: the person finished or started over.
    step: int | None = Field(ge=1)


class VideoOut(BaseModel):
    url: str
    expires_at: datetime


class FrameOut(BaseModel):
    id: str
    t: float  # seconds into the video
    url: str


# --- collections


class CollectionOut(BaseModel):
    id: str
    name: str
    recipe_ids: list[str]


class CollectionCreate(RequestModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


# --- uploads


class PresignIn(RequestModel):
    filename: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
    content_type: str
    size: int = Field(gt=0)


class PresignOut(BaseModel):
    upload_id: str
    url: str
    method: Literal["PUT"]
    headers: dict[str, str]
    expires_at: datetime


# --- jobs


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    BLOCKED = "blocked"  # reached a stage this build does not implement yet


class StageStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    UNAVAILABLE = "unavailable"


class StageOut(BaseModel):
    key: str
    status: StageStatus


class JobError(BaseModel):
    code: str
    message: str


class JobOut(BaseModel):
    id: str
    recipe_id: str
    recipe_title: str
    status: JobStatus
    stages: list[StageOut]
    error: JobError | None
    attempt: int
    created_at: datetime
    updated_at: datetime


class JobCreate(RequestModel):
    recipe_id: str
