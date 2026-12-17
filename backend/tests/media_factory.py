"""Builds small real videos with FFmpeg, with known content at known times."""

import subprocess
from functools import cache
from pathlib import Path

from app.media.ffmpeg import find_ffmpeg


def ffmpeg(*args: str | Path) -> None:
    subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *map(str, args)],
        check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=120,
    )


def colours(path: Path, segments: list[tuple[str, float]], audio: bool = True) -> Path:
    """An MP4 that shows each colour for the given number of seconds, with a tone as its audio."""
    args: list[str | Path] = []
    for colour, seconds in segments:
        args += ["-f", "lavfi", "-i", f"color=c={colour}:s=320x240:r=25:d={seconds}"]
    total = sum(s for _, s in segments)
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={total}"]
    inputs = "".join(f"[{i}:v]" for i in range(len(segments)))
    args += ["-filter_complex", f"{inputs}concat=n={len(segments)}:v=1:a=0[v]", "-map", "[v]"]
    if audio:
        args += ["-map", f"{len(segments)}:a", "-c:a", "aac"]
    ffmpeg(*args, "-c:v", "libx264", "-pix_fmt", "yuv420p", path)
    return path


@cache
def tiny_webm_bytes() -> bytes:
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "tiny.webm"
        ffmpeg(
            "-f", "lavfi", "-i", "testsrc=s=160x120:r=10:d=1", "-f", "lavfi", "-i", "sine=duration=1",
            "-c:v", "libvpx", "-b:v", "50k", "-c:a", "libopus", out,
        )
        return out.read_bytes()
