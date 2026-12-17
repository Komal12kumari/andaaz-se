"""Daily ceilings on the calls that cost money."""

from datetime import UTC, datetime
from enum import StrEnum

from app.core.config import Settings
from app.core.errors import TooManyRequests
from app.repositories.base import UsageRepository


class Paid(StrEnum):
    VIDEO = "videos"
    QUESTION = "questions"
    PHOTO = "photos"
    UPLOAD = "uploads"


_MESSAGES = {
    Paid.VIDEO: "You’ve reached today’s limit for processing videos. It resets at midnight UTC.",
    Paid.QUESTION: "You’ve reached today’s limit for questions to the assistant. It resets at midnight UTC.",
    Paid.PHOTO: "You’ve reached today’s limit for photo checks. It resets at midnight UTC.",
    Paid.UPLOAD: "You’ve reached today’s limit for uploading videos. It resets at midnight UTC.",
}


class Quota:
    def __init__(self, usage: UsageRepository, settings: Settings):
        self.usage = usage
        self.settings = settings

    def spend(self, owner_id: str, kind: Paid) -> None:
        """Counts one paid operation, or raises before it happens. A call that later fails still counts."""
        day = datetime.now(UTC).date().isoformat()
        if not self.usage.consume(f"{kind}:{owner_id}", day, getattr(self.settings, f"ai_daily_{kind}")):
            raise TooManyRequests(_MESSAGES[kind], code="daily_limit")
        if not self.usage.consume(f"{kind}:*", day, getattr(self.settings, f"ai_daily_{kind}_total")):
            raise TooManyRequests(
                "This Virasat server has reached its daily limit for this. It resets at midnight UTC.",
                code="daily_limit",
            )
