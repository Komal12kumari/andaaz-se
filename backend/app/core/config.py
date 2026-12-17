from enum import StrEnum
from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class AppMode(StrEnum):
    DEMO = "demo"
    AWS = "aws"
    FREE = "free"  # Strands agents on Gemini's API, speech to text on this machine with Whisper


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=REPO_ROOT / ".env", extra="ignore")

    app_mode: AppMode = AppMode.DEMO
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]

    # Which implementation backs each service interface. See app/services/container.py.
    database_backend: str = "sqlite"  # sqlite | dynamodb
    storage_backend: str = "local"  # local | s3
    auth_backend: str = "local"  # local | cognito

    dynamodb_table: str | None = None
    cognito_user_pool_id: str | None = None
    cognito_client_id: str | None = None
    cognito_allow_sign_up: bool = False
    session_ttl_hours: int = Field(default=12, gt=0)

    # Ceilings on calls that cost money, per UTC day: per person, and (_total) for everyone together.
    ai_daily_videos: int = Field(default=10, ge=0)
    ai_daily_videos_total: int = Field(default=40, ge=0)
    ai_daily_questions: int = Field(default=60, ge=0)
    ai_daily_questions_total: int = Field(default=400, ge=0)
    ai_daily_photos: int = Field(default=20, ge=0)
    ai_daily_photos_total: int = Field(default=100, ge=0)
    # Only counted with STORAGE_BACKEND=s3, where each one can put MAX_UPLOAD_MB into a paid bucket.
    ai_daily_uploads: int = Field(default=30, ge=0)
    ai_daily_uploads_total: int = Field(default=120, ge=0)

    data_dir: Path = BACKEND_ROOT / ".data"
    sample_data_path: Path = REPO_ROOT / "sample-data" / "recipes.json"
    # Origin the browser uses to reach this API. Local presigned URLs are built from it.
    public_api_url: str = "http://localhost:8000"
    # Signs session tokens and local media URLs. Generated into data_dir when unset.
    session_secret: str | None = None

    max_upload_mb: int = Field(default=500, gt=0)
    presigned_url_ttl_seconds: int = Field(default=600, gt=0)
    playback_url_ttl_seconds: int = Field(default=3600, gt=0)

    # Video processing. FFmpeg is taken from FFMPEG_PATH, then PATH, then the imageio-ffmpeg package.
    ffmpeg_path: str | None = None
    max_video_duration_seconds: int = Field(default=300, gt=0)

    # Used only when APP_MODE=aws. Credentials come from the standard AWS chain, never from these settings.
    aws_region: str | None = None
    aws_profile: str | None = None
    s3_media_bucket: str | None = None
    bedrock_model_id: str | None = None
    bedrock_max_tokens: int = Field(default=8000, gt=0)
    transcribe_language_options: Annotated[list[str], NoDecode] = ["hi-IN", "en-IN"]
    transcribe_poll_seconds: float = Field(default=5.0, gt=0)
    # Used only when APP_MODE=free.
    gemini_api_key: str | None = None
    gemini_model_id: str | None = None
    whisper_model: str = "small"

    # Upper bound on images sent to the model for one video.
    ai_max_frames: int = Field(default=60, gt=0)

    @field_validator(
        "ffmpeg_path", "aws_region", "aws_profile", "s3_media_bucket", "bedrock_model_id",
        "gemini_api_key", "gemini_model_id",
        "dynamodb_table", "cognito_user_pool_id", "cognito_client_id", mode="before"
    )
    @classmethod
    def blank_means_unset(cls, value: object) -> object:
        return value or None

    @field_validator("cors_origins", "transcribe_language_options", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value

    @field_validator("session_secret", mode="before")
    @classmethod
    def blank_is_unset(cls, value: object) -> object:
        return value or None


@lru_cache
def get_settings() -> Settings:
    return Settings()
