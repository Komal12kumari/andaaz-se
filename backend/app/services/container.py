"""Builds the implementation of each service interface selected by settings.

This is the only place that knows which concrete classes exist. AWS adapters are added here.
"""

import json
import os
import secrets
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

import boto3
from pydantic import TypeAdapter

from app.ai.agents import GeminiRecipeModel, StrandsRecipeModel
from app.ai.whisper import WhisperTranscriber
from app.api.throttle import Throttle
from app.ai.kitchen import KitchenModel
from app.ai.transcribe import AmazonTranscriber

from app.core.config import AppMode, Settings
from app.models.recipe import Recipe
from app.repositories import base, dynamodb, sqlite
from app.services import cognito, s3
from app.services.artifacts import Artifacts
from app.services.assistant import LocalSearchAssistant, ModelAssistant, RecipeAssistant
from app.services.quota import Quota
from app.services.auth import AuthProvider, LocalAuthProvider
from app.services.storage import LocalMediaStorage, MediaStorage, utc_in
from app.workflows.pipeline import AiServices, Stage, build_pipeline

ABANDONED_UPLOAD_AGE = timedelta(hours=24)


class ConfigurationError(RuntimeError):
    pass


@dataclass
class Container:
    settings: Settings
    samples: list[Recipe]
    recipes: base.RecipeRepository
    collections: base.CollectionRepository
    uploads: base.UploadRepository
    jobs: base.JobRepository
    storage: MediaStorage
    auth: AuthProvider
    assistant: RecipeAssistant
    pipeline: list[Stage]
    artifacts: Artifacts
    quota: Quota
    kitchen: KitchenModel | None  # None in demo mode
    auth_by_address: Throttle = field(default_factory=lambda: Throttle(limit=30, window_seconds=300))
    auth_by_email: Throttle = field(default_factory=lambda: Throttle(limit=10, window_seconds=300))

    def remove_abandoned_uploads(self) -> None:
        for upload_id in self.uploads.unattached_before(utc_in(0) - ABANDONED_UPLOAD_AGE):
            self.storage.delete(upload_id)
            self.uploads.delete(upload_id)


def _load_secret(settings: Settings) -> bytes:
    if settings.session_secret:
        return settings.session_secret.encode()
    path: Path = settings.data_dir / "secret.key"
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text().strip().encode()


def build_ai_services(settings: Settings) -> AiServices | None:
    """The transcriber and model for the selected mode. Demo mode has neither, and only aws mode builds AWS clients."""
    if settings.app_mode is AppMode.DEMO:
        return None
    if settings.app_mode is AppMode.FREE:
        if not settings.gemini_api_key or not settings.gemini_model_id:
            raise ConfigurationError(
                "APP_MODE=free needs GEMINI_API_KEY and GEMINI_MODEL_ID to be set. See docs/FREE_SETUP.md, or set APP_MODE=demo. "
                "The app will not fall back to demo mode on its own."
            )
        return AiServices(
            transcriber=WhisperTranscriber(settings.whisper_model, settings.data_dir / "models"),
            model=GeminiRecipeModel(settings.gemini_api_key, settings.gemini_model_id),
        )
    required = {
        "AWS_REGION": settings.aws_region,
        "S3_MEDIA_BUCKET": settings.s3_media_bucket,
        "BEDROCK_MODEL_ID": settings.bedrock_model_id,
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise ConfigurationError(
            f"APP_MODE=aws needs {', '.join(missing)} to be set. See docs/AWS_SETUP.md, or set APP_MODE=demo. "
            "The app will not fall back to demo mode on its own."
        )
    if not settings.transcribe_language_options:
        raise ConfigurationError("TRANSCRIBE_LANGUAGE_OPTIONS needs at least one language code, e.g. hi-IN,en-IN.")
    try:
        session = boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
    except Exception as exc:
        raise ConfigurationError(f"Could not create an AWS session ({type(exc).__name__}). Check AWS_PROFILE.") from exc
    return AiServices(
        transcriber=AmazonTranscriber(
            session.client("s3"), session.client("transcribe"), settings.s3_media_bucket,
            settings.transcribe_language_options, poll_seconds=settings.transcribe_poll_seconds,
        ),
        model=StrandsRecipeModel(session, settings.bedrock_model_id, settings.bedrock_max_tokens),
    )


def _session(settings: Settings, setting: str, required: dict[str, str | None]) -> boto3.Session:
    missing = [name for name, value in {"AWS_REGION": settings.aws_region, **required}.items() if not value]
    if missing:
        raise ConfigurationError(f"{setting} needs {', '.join(missing)} to be set. See docs/DEPLOY.md.")
    try:
        return boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
    except Exception as exc:
        raise ConfigurationError(f"Could not create an AWS session ({type(exc).__name__}). Check AWS_PROFILE.") from exc


def build_container(settings: Settings) -> Container:
    ai = build_ai_services(settings)
    supported = {
        "DATABASE_BACKEND": (settings.database_backend, ("sqlite", "dynamodb")),
        "STORAGE_BACKEND": (settings.storage_backend, ("local", "s3")),
        "AUTH_BACKEND": (settings.auth_backend, ("local", "cognito")),
    }
    for name, (value, options) in supported.items():
        if value not in options:
            raise ConfigurationError(f"{name}={value!r} has no implementation. Supported: {', '.join(options)}.")

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    samples = TypeAdapter(list[Recipe]).validate_python(
        json.loads(settings.sample_data_path.read_text(encoding="utf-8"))
    )
    secret = _load_secret(settings)
    if settings.database_backend == "dynamodb":
        session = _session(settings, "DATABASE_BACKEND=dynamodb", {"DYNAMODB_TABLE": settings.dynamodb_table})
        table = dynamodb.Table(session, settings.dynamodb_table or "")
        recipes, uploads = dynamodb.DynamoRecipes(table), dynamodb.DynamoUploads(table)
        collections, jobs, usage = dynamodb.DynamoCollections(table), dynamodb.DynamoJobs(table), dynamodb.DynamoUsage(table)
    else:
        db = sqlite.Database(settings.data_dir / "virasat.db")
        recipes, uploads = sqlite.SqliteRecipes(db), sqlite.SqliteUploads(db)
        collections, jobs, usage = sqlite.SqliteCollections(db), sqlite.SqliteJobs(db), sqlite.SqliteUsage(db)
    if settings.storage_backend == "s3":
        session = _session(settings, "STORAGE_BACKEND=s3", {"S3_MEDIA_BUCKET": settings.s3_media_bucket})
        s3_client = s3.client(session)
        storage: MediaStorage = s3.S3MediaStorage(s3_client, settings.s3_media_bucket or "")
        artifacts = Artifacts(settings.data_dir / "work", s3.S3Mirror(s3_client, settings.s3_media_bucket or ""))
    else:
        storage = LocalMediaStorage(settings.data_dir / "media", settings.public_api_url, secret)
        artifacts = Artifacts(settings.data_dir / "work")
    auth: AuthProvider
    if settings.auth_backend == "cognito":
        session = _session(settings, "AUTH_BACKEND=cognito", {
            "COGNITO_USER_POOL_ID": settings.cognito_user_pool_id, "COGNITO_CLIENT_ID": settings.cognito_client_id,
        })
        auth = cognito.CognitoAuth(
            cognito.client(session), settings.cognito_user_pool_id or "", settings.cognito_client_id or "", secret,
            recipes, samples, ttl_seconds=settings.session_ttl_hours * 3600, allow_sign_up=settings.cognito_allow_sign_up,
        )
    else:
        auth = LocalAuthProvider(secret, recipes, samples)
    return Container(
        settings=settings,
        samples=samples,
        recipes=recipes,
        collections=collections,
        uploads=uploads,
        jobs=jobs,
        storage=storage,
        auth=auth,
        assistant=ModelAssistant(ai.model, "gemini" if settings.app_mode is AppMode.FREE else "bedrock") if ai else LocalSearchAssistant(),
        kitchen=ai.model if ai else None,
        quota=Quota(usage, settings),
        pipeline=build_pipeline(
            recipes, uploads, storage, artifacts,
            ffmpeg_path=settings.ffmpeg_path,
            max_video_seconds=settings.max_video_duration_seconds,
            max_ai_frames=settings.ai_max_frames,
            ai=ai,
        ),
        artifacts=artifacts,
    )
