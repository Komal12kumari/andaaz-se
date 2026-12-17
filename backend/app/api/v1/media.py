"""Upload presigning, plus the signed endpoints that stand in for S3 in local mode."""

import re
import uuid
from datetime import UTC, datetime
from pathlib import PurePath

from fastapi import APIRouter, Request, status
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.api.deps import Owner, Services
from app.core.errors import Conflict, NotFound, TooLarge, UnsupportedMedia
from app.core.responses import ApiResponse, ok
from app.models.api import PresignIn, PresignOut
from app.repositories.base import Upload
from app.services.quota import Paid
from app.services.storage import ALLOWED_TYPES, LocalMediaStorage, utc_in

router = APIRouter(tags=["uploads"])


@router.post("/uploads/presign", response_model=ApiResponse[PresignOut], status_code=status.HTTP_201_CREATED)
def presign(body: PresignIn, owner: Owner, services: Services):
    extensions = ALLOWED_TYPES.get(body.content_type)
    if not extensions or PurePath(body.filename).suffix.lower() not in extensions:
        raise UnsupportedMedia("Choose an MP4, MOV or WebM video.")
    limit_mb = services.settings.max_upload_mb
    if body.size > limit_mb * 1024 * 1024:
        raise TooLarge(f"That video is over {limit_mb} MB.")

    if services.settings.storage_backend == "s3":
        services.quota.spend(owner, Paid.UPLOAD)
    services.remove_abandoned_uploads()
    upload = Upload(
        id=uuid.uuid4().hex, owner_id=owner, filename=body.filename, content_type=body.content_type,
        size=body.size, sha256=None, created_at=datetime.now(UTC),
    )
    services.uploads.create(upload)
    expires_at = utc_in(services.settings.presigned_url_ttl_seconds)
    return ok(PresignOut(
        upload_id=upload.id, url=services.storage.upload_url(upload, expires_at),
        method="PUT", headers=services.storage.upload_headers(upload), expires_at=expires_at,
    ))


def _local(services: Services) -> LocalMediaStorage:
    """The /media routes stand in for S3. When real S3 is configured they don't exist."""
    if not isinstance(services.storage, LocalMediaStorage):
        raise NotFound("That link doesn’t exist.")
    return services.storage


@router.put("/media/{upload_id}", response_model=ApiResponse[None], include_in_schema=False)
async def receive(upload_id: str, expires: int, signature: str, request: Request, services: Services):
    storage = _local(services)
    storage.check_signature("PUT", upload_id, expires, signature)
    upload = await run_in_threadpool(services.uploads.get, upload_id)
    if upload is None:
        raise NotFound("That upload doesn’t exist.")
    if upload.sha256 is not None:
        raise Conflict("This video has already been uploaded.", code="already_uploaded")

    temp, sha256 = await storage.receive(upload_id, upload.content_type, upload.size, request.stream())
    try:
        storage.commit(upload_id, temp)
    finally:
        temp.unlink(missing_ok=True)
    if not await run_in_threadpool(services.uploads.mark_stored, upload_id, sha256):
        raise Conflict("This video has already been uploaded.", code="already_uploaded")
    return ok(None)


@router.get("/media/{upload_id}", include_in_schema=False)
def play(upload_id: str, expires: int, signature: str, services: Services):
    storage = _local(services)
    storage.check_signature("GET", upload_id, expires, signature)
    upload = services.uploads.get(upload_id)
    path = storage.path(upload_id)
    if upload is None or not path.is_file():
        raise NotFound("That video no longer exists.")
    # FileResponse handles Range requests, which the player needs for seeking.
    return FileResponse(
        path, media_type=upload.content_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@router.get("/media/{upload_id}/frames/{frame_id}", include_in_schema=False)
def frame(upload_id: str, frame_id: str, expires: int, signature: str, services: Services):
    storage = _local(services)
    storage.check_signature("GET", f"{upload_id}/frames/{frame_id}", expires, signature)
    if not re.fullmatch(r"[sfa]\d{5,}", frame_id) or services.uploads.get(upload_id) is None:
        raise NotFound("That frame no longer exists.")
    storage.path(upload_id)  # validates the id
    path = services.artifacts.root / upload_id / "frames" / f"{frame_id}.jpg"
    if not path.is_file():
        raise NotFound("That frame no longer exists.")
    return FileResponse(
        path, media_type="image/jpeg",
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )
