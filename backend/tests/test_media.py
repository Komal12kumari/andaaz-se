"""FFmpeg, OpenCV and PySceneDetect, run for real against generated videos with known content."""

import subprocess

import cv2
import numpy as np
import pytest

from app.media import ffmpeg as media
from app.media import frames
from tests.media_factory import colours, ffmpeg

FF = media.find_ffmpeg()


def onset_seconds(flac, threshold=1500) -> float:
    raw = subprocess.run(
        [FF, "-loglevel", "error", "-i", str(flac), "-f", "s16le", "-"], capture_output=True, check=True
    ).stdout
    samples = np.abs(np.frombuffer(raw, dtype=np.int16).astype(np.int32))
    return float(np.argmax(samples > threshold)) / media.AUDIO_RATE


def test_prepare_produces_a_constant_rate_proxy_and_16k_audio(tmp_path):
    source = colours(tmp_path / "in.mp4", [("red", 3), ("blue", 3)])
    result = media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    assert result.has_audio
    assert result.duration_s == pytest.approx(6, abs=0.3)
    capture = cv2.VideoCapture(str(tmp_path / "out" / "proxy.mp4"))
    assert capture.get(cv2.CAP_PROP_FPS) == pytest.approx(media.PROXY_FPS)
    capture.release()
    assert (tmp_path / "out" / "audio.flac").stat().st_size > 0
    assert not list((tmp_path / "out").glob("*.part.*"))


def test_video_without_audio(tmp_path):
    source = colours(tmp_path / "silent.mp4", [("red", 2)], audio=False)
    result = media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    assert not result.has_audio
    assert not (tmp_path / "out" / "audio.flac").exists()


def test_audio_that_starts_late_stays_on_the_video_timeline(tmp_path):
    """A tone that begins 2 s into the container must be at 2 s in the extracted audio, not at 0."""
    source = tmp_path / "late.mp4"
    ffmpeg(
        "-f", "lavfi", "-i", "color=c=red:s=160x120:r=25:d=6",
        "-itsoffset", "2", "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
        "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", source,
    )
    media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    assert onset_seconds(tmp_path / "out" / "audio.flac") == pytest.approx(2.0, abs=0.15)


def test_video_that_starts_late_stays_on_the_audio_timeline(tmp_path):
    source = tmp_path / "late-video.mp4"
    ffmpeg(
        "-f", "lavfi", "-i", "sine=frequency=440:duration=8",
        "-itsoffset", "2", "-f", "lavfi",
        "-i", "color=c=red:s=160x120:r=25:d=3[a];color=c=blue:s=160x120:r=25:d=3[b];[a][b]concat",
        "-map", "1:v", "-map", "0:a", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", source,
    )
    media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    shown = dict(frames.read_frames(tmp_path / "out" / "proxy.mp4", [4.5, 5.5]))
    before, after = shown[45], shown[55]  # red runs from 2 s to 5 s in container time
    assert before[..., 2].mean() > 180 and before[..., 0].mean() < 80
    assert after[..., 0].mean() > 180 and after[..., 2].mean() < 80


def test_webm(tmp_path):
    source = tmp_path / "in.webm"
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x120:r=10:d=2", "-c:v", "libvpx", source)
    assert media.prepare(FF, source, "video/webm", tmp_path / "out", max_seconds=60).duration_s == pytest.approx(2, abs=0.3)


def test_portrait_video_keeps_its_shape(tmp_path):
    source = tmp_path / "tall.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc=s=1080x1920:r=10:d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", source)
    media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    [(_, image)] = list(frames.read_frames(tmp_path / "out" / "proxy.mp4", [0]))
    assert image.shape[:2] == (768, 432)


def test_too_long(tmp_path):
    source = colours(tmp_path / "long.mp4", [("red", 8)])
    with pytest.raises(media.MediaError) as caught:
        media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=5)
    assert caught.value.code == "video_too_long"
    assert not list((tmp_path / "out").iterdir())


@pytest.mark.parametrize("content", [b"\x1a\x45\xdf\xa3 not really a webm", b""])
def test_damaged_file(tmp_path, content):
    source = tmp_path / "bad.webm"
    source.write_bytes(content)
    with pytest.raises(media.MediaError) as caught:
        media.prepare(FF, source, "video/webm", tmp_path / "out", max_seconds=60)
    assert caught.value.code == "unreadable_video"


def test_a_playlist_disguised_as_a_video_is_not_followed(tmp_path):
    secret = colours(tmp_path / "someone-elses.mp4", [("red", 2)])
    source = tmp_path / "evil.mp4"
    source.write_text(f"#EXTM3U\n#EXT-X-TARGETDURATION:2\n#EXTINF:2,\nfile:{secret.as_posix()}\n#EXT-X-ENDLIST\n")
    with pytest.raises(media.MediaError) as caught:
        media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=60)
    assert caught.value.code == "unreadable_video"


def proxy_of(tmp_path, segments):
    source = colours(tmp_path / "in.mp4", segments, audio=False)
    media.prepare(FF, source, "video/mp4", tmp_path / "out", max_seconds=120)
    return tmp_path / "out" / "proxy.mp4"


def test_scene_cuts_are_found_where_they_happen(tmp_path):
    proxy = proxy_of(tmp_path, [("red", 3), ("blue", 4), ("green", 3)])
    scenes = frames.detect_scenes(proxy, 10)
    assert [s.start_s for s in scenes] == pytest.approx([0, 3, 7], abs=0.2)


def test_one_continuous_shot_is_one_scene(tmp_path):
    proxy = proxy_of(tmp_path, [("red", 5)])
    assert len(frames.detect_scenes(proxy, 5)) == 1


def test_keyframe_times_cover_every_scene():
    times = frames.keyframe_times([frames.Scene(0, 9), frames.Scene(9, 10)], every_s=4)
    assert times == [0.3, 4.3, 8.3, 9.3]


@pytest.mark.parametrize("t,channel", [(1.0, 2), (2.8, 2), (3.3, 0), (6.5, 0)])
def test_frames_are_extracted_at_the_requested_time(tmp_path, t, channel):
    proxy = proxy_of(tmp_path, [("red", 3), ("blue", 4)])
    [(_, image)] = list(frames.read_frames(proxy, [t]))
    assert int(np.argmax(image.reshape(-1, 3).mean(axis=0))) == channel


def test_time_past_the_end_gives_the_last_frame(tmp_path):
    proxy = proxy_of(tmp_path, [("red", 2)])
    assert [index for index, _ in frames.read_frames(proxy, [99])] == [19]


def test_identical_frames_are_stored_once(tmp_path):
    proxy = proxy_of(tmp_path, [("red", 6)])
    saved = frames.extract(proxy, [0.5, 1.5, 2.5, 3.5, 4.5], tmp_path / "frames", "s")
    assert [f.t for f in saved] == [0.5]
    assert saved[0].duplicates == (1.5, 2.5, 3.5, 4.5)
    assert len(list((tmp_path / "frames").glob("*.jpg"))) == 1


def test_different_frames_are_all_kept(tmp_path):
    proxy = proxy_of(tmp_path, [("red", 2), ("blue", 2), ("green", 2)])
    saved = frames.extract(proxy, [1, 3, 5], tmp_path / "frames", "s")
    assert [f.t for f in saved] == [1, 3, 5]


def pan(colour, spoon=False):
    image = np.full((240, 320, 3), 40, np.uint8)
    cv2.circle(image, (160, 120), 100, colour, -1)
    if spoon:
        cv2.rectangle(image, (230, 10), (310, 80), (230, 230, 230), -1)
    return frames.fingerprint(image)


def test_same_shape_different_colour_is_not_a_duplicate():
    """Onions browning: nothing moves, only the colour changes."""
    assert not frames.is_duplicate(pan((190, 215, 225)), pan((40, 90, 150)))


def test_something_entering_one_corner_is_not_a_duplicate():
    assert not frames.is_duplicate(pan((40, 90, 150)), pan((40, 90, 150), spoon=True))


def test_sensor_noise_is_a_duplicate():
    rng = np.random.default_rng(7)
    base = np.full((240, 320, 3), 120, np.int16)
    noisy = lambda: frames.fingerprint(np.clip(base + rng.integers(-6, 7, base.shape), 0, 255).astype(np.uint8))  # noqa: E731
    assert frames.is_duplicate(noisy(), noisy())
