"""Turns an uploaded video into the two files the pipeline works from, using FFmpeg.

- proxy.mp4: constant frame rate, small, no audio. Frame i is what was on screen at i / PROXY_FPS seconds.
- audio.flac: 16 kHz mono. Sample n is what was heard at n / 16000 seconds.

Both are produced by one FFmpeg invocation and both start at container time zero, even when one of the
source streams starts late. Everything downstream (transcript times, frame times, step times) relies on that.
"""

import os
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import cv2

PROXY_FPS = 10
PROXY_MAX_SIDE = 768
AUDIO_RATE = 16_000

# The demuxer is fixed from the verified upload type. Letting FFmpeg probe untrusted bytes would let a
# crafted file select a playlist demuxer and make FFmpeg read other files or URLs.
DEMUXERS = {
    "video/mp4": "mov",
    "video/quicktime": "mov",
    "video/webm": "matroska",
}


class MediaError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Prepared:
    duration_s: float
    has_audio: bool


def find_ffmpeg(configured: str | None = None) -> str:
    """FFMPEG_PATH if set, then ffmpeg on PATH, then the binary that ships with imageio-ffmpeg."""
    if configured:
        found = shutil.which(configured)
        if not found:
            raise MediaError("ffmpeg_missing", "FFMPEG_PATH is set, but no FFmpeg was found there.")
        return found
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, RuntimeError):
        raise MediaError("ffmpeg_missing", "FFmpeg is not installed on the server.") from None


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            args, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise MediaError("media_timeout", "Reading this video took too long. Try a shorter clip.") from None


def _input_args(source: Path, demuxer: str) -> list[str]:
    return ["-protocol_whitelist", "file", "-f", demuxer, "-i", str(source)]


def has_stream(ffmpeg: str, source: Path, demuxer: str, kind: str) -> bool:
    # With no output file FFmpeg prints the stream list and exits non-zero; that is expected.
    result = _run([ffmpeg, "-hide_banner", *_input_args(source, demuxer)], timeout=60)
    return re.search(rf"Stream #\S+.*: {kind}:", result.stderr) is not None


def prepare(
    ffmpeg: str, source: Path, content_type: str, out_dir: Path, max_seconds: int, timeout: int = 600
) -> Prepared:
    demuxer = DEMUXERS[content_type]
    if not has_stream(ffmpeg, source, demuxer, "Video"):
        raise MediaError("unreadable_video", "We couldn’t find a video track in this file. It may be damaged.")
    has_audio = has_stream(ffmpeg, source, demuxer, "Audio")

    out_dir.mkdir(parents=True, exist_ok=True)
    proxy, audio = out_dir / "proxy.mp4", out_dir / "audio.flac"
    proxy_tmp, audio_tmp = out_dir / "proxy.part.mp4", out_dir / "audio.part.flac"

    # Decode at most one second past the limit: enough to know the video is too long, and no more work.
    # The duration in the file header is not trusted (and browser recordings often have none).
    cap = str(max_seconds + 1)
    scale = (
        f"scale=w='min({PROXY_MAX_SIDE},iw)':h='min({PROXY_MAX_SIDE},ih)'"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2"
    )
    args = [
        ffmpeg, "-hide_banner", "-nostdin", "-y", "-loglevel", "error", *_input_args(source, demuxer),
        "-map", "0:v:0", "-an", "-sn", "-dn", "-t", cap,
        "-vf", f"fps={PROXY_FPS}:start_time=0,{scale}",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p",
        "-map_metadata", "-1", str(proxy_tmp),
    ]
    if has_audio:
        args += [
            "-map", "0:a:0", "-vn", "-sn", "-dn", "-t", cap,
            "-af", "aresample=async=1:first_pts=0", "-ac", "1", "-ar", str(AUDIO_RATE),
            "-c:a", "flac", "-map_metadata", "-1", str(audio_tmp),
        ]
    try:
        result = _run(args, timeout=timeout)
        if result.returncode != 0:
            raise MediaError("unreadable_video", "We couldn’t read this video. It may be damaged or incomplete.")

        capture = cv2.VideoCapture(str(proxy_tmp))
        try:
            frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        finally:
            capture.release()
        duration = frames / PROXY_FPS
        if frames < 1:
            raise MediaError("unreadable_video", "This video has no frames we can read.")
        if duration > max_seconds + 0.5:
            minutes, seconds = divmod(max_seconds, 60)
            limit = f"{minutes} min" if not seconds else f"{minutes} min {seconds} s"
            raise MediaError("video_too_long", f"This video is longer than the {limit} limit. Trim it and upload it again.")

        os.replace(proxy_tmp, proxy)
        if has_audio:
            os.replace(audio_tmp, audio)
    finally:
        proxy_tmp.unlink(missing_ok=True)
        audio_tmp.unlink(missing_ok=True)
    return Prepared(duration_s=round(duration, 2), has_audio=has_audio)
