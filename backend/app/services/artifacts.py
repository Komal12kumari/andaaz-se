"""Derived data for one uploaded video: frames, transcript, alignment, model output.

Kept in one directory per upload, so deleting a recipe deletes everything that was derived from its video,
and so nothing is ever shared between two people's uploads. With S3 storage, the directory is a cache: the
JSON results and the frames are mirrored to the bucket and fetched back if this machine doesn't have them.
"""

import os
import shutil
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, TypeAdapter


class Mirror(Protocol):
    def get(self, upload_id: str, name: str) -> bytes | None: ...
    def put(self, upload_id: str, name: str, data: bytes) -> None: ...
    def names(self, upload_id: str, prefix: str) -> set[str]: ...
    def delete(self, upload_id: str) -> None: ...


class Artifacts:
    def __init__(self, root: Path, mirror: Mirror | None = None):
        self.root = root
        self.mirror = mirror

    def dir(self, upload_id: str) -> Path:
        if len(upload_id) != 32 or not all(ch in "0123456789abcdef" for ch in upload_id):
            raise ValueError("invalid upload id")
        path = self.root / upload_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def read[T: BaseModel](self, upload_id: str, name: str, model: type[T]) -> T | None:
        return self.read_json(upload_id, name, TypeAdapter(model))

    def require[T: BaseModel](self, upload_id: str, name: str, model: type[T]) -> T:
        value = self.read(upload_id, name, model)
        if value is None:
            raise FileNotFoundError(name)
        return value

    def _bytes(self, upload_id: str, name: str) -> bytes | None:
        path = self.root / upload_id / name
        if path.is_file():
            return path.read_bytes()
        if self.mirror is None:
            return None
        data = self.mirror.get(upload_id, name)
        if data is not None:
            self._save(upload_id, name, data)
        return data

    def _save(self, upload_id: str, name: str, data: bytes) -> None:
        path = self.dir(upload_id) / name
        path.parent.mkdir(exist_ok=True)
        temp = path.with_name(path.name + ".part")
        temp.write_bytes(data)
        os.replace(temp, path)

    def read_json[T](self, upload_id: str, name: str, adapter: TypeAdapter[T]) -> T | None:
        data = self._bytes(upload_id, name)
        return adapter.validate_json(data) if data is not None else None

    def write(self, upload_id: str, name: str, value: object) -> None:
        self.write_json(upload_id, name, TypeAdapter(type(value)), value)

    def write_json[T](self, upload_id: str, name: str, adapter: TypeAdapter[T], value: T) -> None:
        data = adapter.dump_json(value)
        if self.mirror:
            self.mirror.put(upload_id, name, data)
        self._save(upload_id, name, data)

    def frame(self, upload_id: str, frame_id: str) -> bytes | None:
        return self._bytes(upload_id, f"frames/{frame_id}.jpg")

    def pull_frames(self, upload_id: str) -> None:
        if self.mirror:
            for name in self.mirror.names(upload_id, "frames/"):
                self._bytes(upload_id, name)

    def push_frames(self, upload_id: str) -> None:
        folder = self.root / upload_id / "frames"
        if self.mirror and folder.is_dir():
            stored = self.mirror.names(upload_id, "frames/")
            for path in folder.glob("*.jpg"):
                if f"frames/{path.name}" not in stored:
                    self.mirror.put(upload_id, f"frames/{path.name}", path.read_bytes())

    def delete(self, upload_id: str) -> None:
        if self.mirror:
            self.mirror.delete(upload_id)
        path = self.root / upload_id
        if path.is_dir():
            shutil.rmtree(path)
