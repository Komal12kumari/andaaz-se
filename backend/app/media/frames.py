"""Scene detection, timestamp-based frame extraction and duplicate frame filtering.

All functions work on the constant-frame-rate proxy from ffmpeg.py, so a timestamp maps to exactly one frame.
"""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from scenedetect import ContentDetector, detect

from app.media.ffmpeg import PROXY_FPS


@dataclass(frozen=True)
class Scene:
    start_s: float
    end_s: float


def detect_scenes(proxy: Path, duration_s: float) -> list[Scene]:
    found = detect(str(proxy), ContentDetector(threshold=27.0, min_scene_len=PROXY_FPS), start_in_scene=True)
    scenes = [Scene(round(a.seconds, 2), round(b.seconds, 2)) for a, b in found]
    return scenes or [Scene(0.0, duration_s)]


def keyframe_times(scenes: list[Scene], every_s: float = 4.0) -> list[float]:
    """One frame just inside each scene, then one every `every_s` while the scene lasts."""
    times = []
    for scene in scenes:
        t = scene.start_s + min(0.3, (scene.end_s - scene.start_s) / 2)
        while t < scene.end_s:
            times.append(round(t, 1))
            t += every_s
    return times


def frame_index(t: float) -> int:
    return max(0, round(t * PROXY_FPS))


def read_frames(proxy: Path, times: Iterable[float]) -> Iterator[tuple[int, np.ndarray]]:
    """Yields (frame index, BGR image) for each distinct frame shown at `times`, in time order.

    Decodes sequentially instead of seeking: seeking in H.264 can land on a neighbouring frame.
    A time past the end of the video yields the last frame.
    """
    wanted = sorted({frame_index(t) for t in times})
    if not wanted:
        return
    capture = cv2.VideoCapture(str(proxy))
    try:
        if not capture.isOpened():
            raise RuntimeError("the proxy video could not be opened")
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        wanted = sorted({min(i, total - 1) for i in wanted})
        position = 0
        for target in wanted:
            while position < target:
                if not capture.grab():
                    return
                position += 1
            ok, image = capture.read()
            if not ok:
                return
            position += 1
            yield target, image
    finally:
        capture.release()


@dataclass(frozen=True)
class Fingerprint:
    structure: np.ndarray  # 64-bit difference hash: what shapes are where
    colour: np.ndarray  # 8x8 Lab thumbnail: what colour each region is


def fingerprint(image: np.ndarray) -> Fingerprint:
    grey = cv2.cvtColor(cv2.resize(image, (9, 8), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.int16)
    # The margin keeps sensor noise in flat areas from flipping bits.
    structure = (grey[:, 1:] - grey[:, :-1]) > 4
    colour = cv2.cvtColor(cv2.resize(image, (8, 8), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2LAB).astype(np.float32)
    return Fingerprint(structure.flatten(), colour)


def is_duplicate(a: Fingerprint, b: Fingerprint, max_bits: int = 6, max_colour: float = 6.0) -> bool:
    """Both tests must agree.

    A perceptual hash alone would discard the frames that matter most in cooking: onions going from
    white to brown barely change shape. So a frame is only a duplicate if its colour is unchanged too.
    """
    if int(np.count_nonzero(a.structure != b.structure)) > max_bits:
        return False
    # Largest regional change, not the average: a spoonful landing in one corner must count.
    regional = np.linalg.norm(a.colour - b.colour, axis=2)
    return float(np.percentile(regional, 90)) <= max_colour


@dataclass(frozen=True)
class SavedFrame:
    id: str
    t: float
    duplicates: tuple[float, ...]  # times of later frames that were dropped as identical to this one


def extract(proxy: Path, times: Iterable[float], out_dir: Path, prefix: str) -> list[SavedFrame]:
    """Writes the frames at `times` as JPEGs, skipping any that duplicate the previous kept frame.

    Comparison is against the last *kept* frame, so a slow change accumulates until it is kept.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    kept: list[tuple[float, list[float]]] = []
    last: Fingerprint | None = None
    images: list[np.ndarray] = []
    for index, image in read_frames(proxy, times):
        t = round(index / PROXY_FPS, 1)
        current = fingerprint(image)
        if last is not None and is_duplicate(last, current):
            kept[-1][1].append(t)
            continue
        kept.append((t, []))
        images.append(image)
        last = current

    saved = []
    for (t, duplicates), image in zip(kept, images, strict=True):
        frame_id = f"{prefix}{round(t * 10):05d}"
        ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            raise RuntimeError("JPEG encoding failed")
        # write_bytes rather than imwrite: imwrite cannot open non-ASCII paths on Windows.
        (out_dir / f"{frame_id}.jpg").write_bytes(encoded.tobytes())
        saved.append(SavedFrame(frame_id, t, tuple(duplicates)))
    return saved
