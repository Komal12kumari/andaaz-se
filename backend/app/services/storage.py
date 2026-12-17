"""Media storage behind an S3-shaped interface: the client uploads to, and plays from, signed URLs."""

import hashlib
import hmac
import os
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol
from urllib.parse import urlencode

from app.core.errors import Forbidden, Invalid, TooLarge, UnsupportedMedia
from app.repositories.base import Upload

ALLOWED_TYPES = {
    "video/mp4": {".mp4"},
    "video/quicktime": {".mov"},
    "video/webm": {".webm"},
}


def looks_like(content_type: str, head: bytes) -> bool:
    """Checks the container signature, so a renamed file is not accepted as video."""
    if content_type == "video/webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if content_type == "video/mp4":
        return head[4:8] == b"ftyp"
    if content_type == "video/quicktime":
        return head[4:8] in {b"ftyp", b"moov", b"mdat", b"wide", b"free"}
    return False


def utc_in(seconds: int) -> datetime:
    return datetime.fromtimestamp(int(time.time()) + seconds, UTC)


class MediaStorage(Protocol):
    # True if an upload URL can recreate a file after `delete`.
    links_outlive_deletion: bool

    def upload_url(self, upload: Upload, expires_at: datetime) -> str: ...
    def upload_headers(self, upload: Upload) -> dict[str, str]:
        """Headers the browser must send with the PUT to `upload_url`."""
        ...
    def finalize(self, upload: Upload) -> str | None:
        """For storage the browser writes to directly: checks what arrived and returns a fingerprint of it.

        None means nothing has arrived. Raises if what arrived is not the declared video.
        """
        ...
    def playback_url(self, upload_id: str, expires_at: datetime) -> str: ...
    def frame_url(self, upload_id: str, frame_id: str, expires_at: datetime) -> str: ...
    def local_copy(self, upload_id: str, work: Path) -> AbstractContextManager[Path]:
        """The video as a file on this machine, for FFmpeg."""
        ...
    def verify(self, upload_id: str, content_type: str, size: int, sha256: str) -> str | None:
        """Returns None if the stored object is intact, otherwise an error code."""
        ...
    def delete(self, upload_id: str) -> None: ...


class LocalMediaStorage:
    links_outlive_deletion = False  # `receive` needs the upload's record, which deletion removes

    def __init__(self, root: Path, public_api_url: str, secret: bytes):
        self.root = root
        self.base = public_api_url.rstrip("/") + "/api/v1/media/"
        self.secret = secret
        root.mkdir(parents=True, exist_ok=True)

    def path(self, upload_id: str) -> Path:
        # Ids are server-generated hex. Refuse anything else before touching the filesystem.
        if len(upload_id) != 32 or not all(ch in "0123456789abcdef" for ch in upload_id):
            raise Forbidden("Invalid media link.")
        return self.root / upload_id

    def _signature(self, method: str, upload_id: str, expires: int) -> str:
        message = f"{method}\n{upload_id}\n{expires}".encode()
        return hmac.new(self.secret, message, hashlib.sha256).hexdigest()

    def _url(self, method: str, upload_id: str, expires_at: datetime) -> str:
        expires = int(expires_at.timestamp())
        query = urlencode({"expires": expires, "signature": self._signature(method, upload_id, expires)})
        return f"{self.base}{upload_id}?{query}"

    def upload_url(self, upload: Upload, expires_at: datetime) -> str:
        return self._url("PUT", upload.id, expires_at)

    def upload_headers(self, upload: Upload) -> dict[str, str]:
        return {"Content-Type": upload.content_type}

    def finalize(self, upload: Upload) -> str | None:
        return None  # uploads pass through `receive`, which records them itself

    @contextmanager
    def local_copy(self, upload_id: str, work: Path) -> Iterator[Path]:
        yield self.path(upload_id)

    def playback_url(self, upload_id: str, expires_at: datetime) -> str:
        return self._url("GET", upload_id, expires_at)

    def frame_url(self, upload_id: str, frame_id: str, expires_at: datetime) -> str:
        expires = int(expires_at.timestamp())
        signature = self._signature("GET", f"{upload_id}/frames/{frame_id}", expires)
        query = urlencode({"expires": expires, "signature": signature})
        return f"{self.base}{upload_id}/frames/{frame_id}?{query}"

    def check_signature(self, method: str, upload_id: str, expires: int, signature: str) -> None:
        expected = self._signature(method, upload_id, expires)
        if not hmac.compare_digest(expected.encode(), signature.encode()) or expires < time.time():
            raise Forbidden("This media link is invalid or has expired.")

    async def receive(
        self, upload_id: str, content_type: str, size: int, chunks: AsyncIterator[bytes]
    ) -> tuple[Path, str]:
        """Streams a body to a temporary file. Returns (temp path, sha256); the caller commits or discards it."""
        temp = self.path(upload_id).with_suffix(f".{uuid.uuid4().hex}.part")
        digest, received, head = hashlib.sha256(), 0, b""
        try:
            with temp.open("wb") as out:
                async for chunk in chunks:
                    received += len(chunk)
                    if received > size:
                        raise TooLarge("The file is larger than the size declared for this upload.")
                    if len(head) < 16:
                        head += chunk[: 16 - len(head)]
                    digest.update(chunk)
                    out.write(chunk)
            if received != size:
                raise Invalid("The upload was incomplete. Please try again.", code="incomplete_upload")
            if not looks_like(content_type, head):
                raise UnsupportedMedia("That file doesn’t look like an MP4, MOV or WebM video.")
        except BaseException:
            temp.unlink(missing_ok=True)
            raise
        return temp, digest.hexdigest()

    def commit(self, upload_id: str, temp: Path) -> None:
        os.replace(temp, self.path(upload_id))

    def verify(self, upload_id: str, content_type: str, size: int, sha256: str) -> str | None:
        path = self.path(upload_id)
        if not path.is_file():
            return "video_missing"
        digest = hashlib.sha256()
        with path.open("rb") as f:
            head = f.read(16)
            digest.update(head)
            while block := f.read(1024 * 1024):
                digest.update(block)
        if path.stat().st_size != size or digest.hexdigest() != sha256 or not looks_like(content_type, head):
            return "video_corrupted"
        return None

    def delete(self, upload_id: str) -> None:
        self.path(upload_id).unlink(missing_ok=True)
