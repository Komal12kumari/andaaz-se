"""Media storage in a private S3 bucket.

Browsers upload and play through short-lived presigned URLs, so video bytes never pass through the API.

    uploads/<upload id>          the family's video, as uploaded
    work/<upload id>/...         JSON results and frames derived from it
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from time import time
from typing import Any

from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.errors import Forbidden, Invalid, UnsupportedMedia
from app.repositories.base import Upload
from app.services.storage import looks_like


def client(session: Any) -> Any:
    # Virtual addressing puts the region in the host. The global host answers with a redirect for hours after
    # a bucket is created, and a browser won't follow a redirect on a CORS preflight.
    return session.client("s3", config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))


def _missing(exc: ClientError) -> bool:
    return exc.response.get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound")


def _checked(upload_id: str) -> str:
    if len(upload_id) != 32 or not all(ch in "0123456789abcdef" for ch in upload_id):
        raise Forbidden("Invalid media link.")
    return upload_id


class S3MediaStorage:
    links_outlive_deletion = True

    def __init__(self, s3: Any, bucket: str):
        self.s3 = s3
        self.bucket = bucket

    def _key(self, upload_id: str) -> str:
        return f"uploads/{_checked(upload_id)}"

    def _presign(self, operation: str, params: dict[str, Any], expires_at: datetime) -> str:
        return self.s3.generate_presigned_url(
            operation, Params={"Bucket": self.bucket, **params}, ExpiresIn=max(1, int(expires_at.timestamp() - time()))
        )

    def upload_url(self, upload: Upload, expires_at: datetime) -> str:
        # The size and type are part of the signature, and the key can be written only once.
        params = {"Key": self._key(upload.id), "ContentType": upload.content_type, "ContentLength": upload.size, "IfNoneMatch": "*"}
        return self._presign("put_object", params, expires_at)

    def upload_headers(self, upload: Upload) -> dict[str, str]:
        return {"Content-Type": upload.content_type, "If-None-Match": "*"}

    def _head(self, upload_id: str) -> dict | None:
        try:
            return self.s3.head_object(Bucket=self.bucket, Key=self._key(upload_id))
        except ClientError as exc:
            if _missing(exc):
                return None
            raise

    def _inspect(self, upload_id: str, content_type: str, size: int, etag: str) -> bool:
        head = self.s3.get_object(Bucket=self.bucket, Key=self._key(upload_id), Range="bytes=0-15", IfMatch=etag)
        with head["Body"] as body:
            return looks_like(content_type, body.read(16))

    @staticmethod
    def _fingerprint(found: dict) -> str:
        return "etag:" + found["ETag"].strip('"')

    def finalize(self, upload: Upload) -> str | None:
        found = self._head(upload.id)
        if found is None:
            return None
        if found["ContentLength"] != upload.size:
            self.delete(upload.id)
            raise Invalid("The upload was incomplete. Please try again.", code="incomplete_upload")
        if not self._inspect(upload.id, upload.content_type, upload.size, found["ETag"]):
            self.delete(upload.id)
            raise UnsupportedMedia("That file doesn’t look like an MP4, MOV or WebM video.")
        return self._fingerprint(found)

    def verify(self, upload_id: str, content_type: str, size: int, sha256: str) -> str | None:
        found = self._head(upload_id)
        if found is None:
            return "video_missing"
        if found["ContentLength"] != size or self._fingerprint(found) != sha256:
            return "video_corrupted"
        return None

    def playback_url(self, upload_id: str, expires_at: datetime) -> str:
        return self._presign("get_object", {"Key": self._key(upload_id)}, expires_at)

    def frame_url(self, upload_id: str, frame_id: str, expires_at: datetime) -> str:
        key = f"work/{_checked(upload_id)}/frames/{frame_id}.jpg"
        return self._presign("get_object", {"Key": key, "ResponseContentType": "image/jpeg"}, expires_at)

    @contextmanager
    def local_copy(self, upload_id: str, work: Path) -> Iterator[Path]:
        path = work / "source.download"
        try:
            self.s3.download_file(self.bucket, self._key(upload_id), str(path))
            yield path
        finally:
            path.unlink(missing_ok=True)

    def delete(self, upload_id: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=self._key(upload_id))


class S3Mirror:
    def __init__(self, s3: Any, bucket: str):
        self.s3 = s3
        self.bucket = bucket

    def _prefix(self, upload_id: str) -> str:
        return f"work/{_checked(upload_id)}/"

    def get(self, upload_id: str, name: str) -> bytes | None:
        if ".." in name:
            return None
        try:
            return self.s3.get_object(Bucket=self.bucket, Key=self._prefix(upload_id) + name)["Body"].read()
        except ClientError as exc:
            if _missing(exc):
                return None
            raise

    def put(self, upload_id: str, name: str, data: bytes) -> None:
        kind = "image/jpeg" if name.endswith(".jpg") else "application/json"
        self.s3.put_object(Bucket=self.bucket, Key=self._prefix(upload_id) + name, Body=data, ContentType=kind)

    def names(self, upload_id: str, prefix: str) -> set[str]:
        base = self._prefix(upload_id)
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=base + prefix)
        return {item["Key"][len(base):] for page in pages for item in page.get("Contents", [])}

    def delete(self, upload_id: str) -> None:
        pages = self.s3.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=self._prefix(upload_id))
        for page in pages:
            keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if keys:
                result = self.s3.delete_objects(Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True})
                if result.get("Errors"):
                    raise RuntimeError("some derived files could not be deleted")
