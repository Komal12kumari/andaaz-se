"""Persistence interfaces. Every method that touches user data takes the owner id.

Phase 8 adds DynamoDB implementations; nothing outside this package may assume SQL.
"""

from __future__ import annotations

import builtins
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.models.api import (
    CollectionOut,
    DecisionOut,
    JobError,
    JobOut,
    JobStatus,
    RecipeOut,
    RecipePatch,
    StageOut,
)
from app.models.recipe import Recipe


@dataclass(frozen=True)
class Upload:
    id: str
    owner_id: str
    filename: str
    content_type: str
    size: int
    sha256: str | None  # set once the bytes have been received and verified
    created_at: datetime


# How many times a job may be found abandoned mid-run before it is failed. A job that crashes the server
# would otherwise restart forever, repeating paid calls each time.
MAX_RECOVERIES = 3
INTERRUPTED_REPEATEDLY = JobError(
    code="interrupted_repeatedly", message="Processing was interrupted several times, so it was stopped. You can retry it."
)


@dataclass(frozen=True)
class ClaimedJob:
    id: str
    owner_id: str
    recipe_id: str
    stages: builtins.list[StageOut]
    allow_cloud: bool


class RecipeRepository(Protocol):
    def create_owner(self, owner_id: str, samples: builtins.list[Recipe]) -> None: ...
    def owner_exists(self, owner_id: str) -> bool: ...
    def list(self, owner_id: str, *, deleted: bool) -> builtins.list[RecipeOut]: ...
    def get(self, owner_id: str, recipe_id: str) -> RecipeOut | None:
        """Includes soft-deleted recipes."""
        ...
    def create_draft(self, owner_id: str, recipe: RecipeOut, upload_id: str) -> str:
        """Returns the id of the recipe attached to the upload: the new one, or the existing one."""
        ...
    def save_generated(self, owner_id: str, recipe: Recipe) -> None:
        """Stores a generated recipe and marks the draft ready. Family edits are untouched; a ready recipe is never replaced."""
        ...
    def find_by_upload(self, owner_id: str, upload_id: str) -> str | None: ...
    def upload_id_for(self, owner_id: str, recipe_id: str) -> str | None: ...
    def patch(self, owner_id: str, recipe_id: str, patch: RecipePatch) -> None: ...
    def soft_delete(self, owner_id: str, recipe_id: str) -> None: ...
    def purge(self, owner_id: str, recipe_id: str) -> None:
        """Removes the recipe and everything recorded about it, including jobs."""
        ...
    def set_favorite(self, owner_id: str, recipe_id: str, favorite: bool) -> None: ...
    def set_checked(self, owner_id: str, recipe_id: str, ingredient: str, checked: bool) -> None: ...
    def clear_checked(self, owner_id: str, recipe_id: str) -> None: ...
    def set_decision(
        self, owner_id: str, recipe_id: str, interpretation_id: str, decision: DecisionOut | None
    ) -> None: ...
    def set_cooking_step(self, owner_id: str, recipe_id: str, step: int | None) -> None: ...
    def session_epoch(self, owner_id: str) -> int | None:
        """None if the owner doesn't exist. Tokens carry the epoch they were issued in."""
        ...
    def end_sessions(self, owner_id: str) -> None:
        """Invalidates every token issued to this owner so far."""
        ...


class CollectionRepository(Protocol):
    def list(self, owner_id: str) -> builtins.list[CollectionOut]: ...
    def get(self, owner_id: str, collection_id: str) -> CollectionOut | None: ...
    def create(self, owner_id: str, name: str) -> CollectionOut: ...
    def delete(self, owner_id: str, collection_id: str) -> None: ...
    def set_member(self, owner_id: str, collection_id: str, recipe_id: str, member: bool) -> None: ...


class UploadRepository(Protocol):
    def create(self, upload: Upload) -> None: ...
    def get(self, upload_id: str) -> Upload | None: ...
    def mark_stored(self, upload_id: str, sha256: str) -> bool:
        """Returns False if the upload is gone or was already completed."""
        ...
    def delete(self, upload_id: str) -> None: ...
    def release(self, upload_id: str) -> None:
        """Marks an upload whose recipe was purged as unattached, so the abandoned-upload sweep collects it."""
        ...
    def unattached_before(self, cutoff: datetime) -> builtins.list[str]: ...


class JobRepository(Protocol):
    def create_or_get_active(
        self, owner_id: str, recipe_id: str, stages: builtins.list[StageOut], *, allow_cloud: bool
    ) -> tuple[JobOut, bool]:
        """Atomically returns (job, created). At most one queued or running job per recipe."""
        ...
    def get(self, owner_id: str, job_id: str) -> JobOut | None: ...
    def list(self, owner_id: str) -> builtins.list[JobOut]: ...
    def requeue(self, owner_id: str, job_id: str, *, allow_cloud: bool) -> bool:
        """Moves a failed or blocked job back to queued, keeping completed stages."""
        ...
    def claim_next(self) -> ClaimedJob | None: ...
    def save_progress(
        self, job_id: str, status: JobStatus, stages: builtins.list[StageOut], error: JobError | None
    ) -> None: ...
    def is_active(self, owner_id: str, recipe_id: str) -> bool:
        """Whether the recipe has a queued or running job."""
        ...
    def recover_interrupted(self) -> int:
        """Queues jobs left running by a dead worker again. One that keeps being interrupted is failed instead."""
        ...


class UsageRepository(Protocol):
    def consume(self, key: str, day: str, limit: int) -> bool:
        """Atomically adds one to the counter for (key, day) unless it has reached `limit`. False if it has."""
        ...
