"""The processing pipeline, as an ordered list of stages.

Local stages (FFmpeg, OpenCV, PySceneDetect) run in every mode. Cloud stages have a `run` function only
when APP_MODE=aws; in demo mode a job does the local work and then stops as `blocked`.

Each stage writes its result into the upload's work directory and returns early if that result is already
there, so a retry resumes where the last attempt stopped and never repeats a paid call that succeeded.
"""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, TypeAdapter

from app.ai import andaaz, phrases
from app.ai.agents import MAX_IMAGES_PER_CALL, RecipeModel
from app.ai.errors import AiError
from app.ai.grounding import build_recipe
from app.ai.schemas import DraftRecipe, Observation, VisualReading, WordsReading
from app.ai.transcribe import Transcriber
from app.media import alignment, ffmpeg, frames
from app.media.alignment import Transcript, Utterance
from app.models.api import RecipeOut, RecipeStatus, StageOut, StageStatus
from app.repositories.base import ClaimedJob, RecipeRepository, Upload, UploadRepository
from app.services.artifacts import Artifacts
from app.services.storage import MediaStorage


class StageFailed(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Stage:
    key: str
    run: Callable[[ClaimedJob, threading.Event], None] | None  # None: not available in this mode
    cloud: bool = False  # sends data off this machine


@dataclass(frozen=True)
class AiServices:
    transcriber: Transcriber
    model: RecipeModel


class StoredFrame(BaseModel):
    id: str
    t: float


class SceneResult(BaseModel):
    scene_starts: list[float]
    frames: list[StoredFrame]


class AlignedMoment(BaseModel):
    utterance: Utterance
    frame_ids: list[str]


class AlignmentResult(BaseModel):
    moments: list[AlignedMoment]
    frames: list[StoredFrame]


class AndaazResult(BaseModel):
    moments: list[andaaz.MomentEvidence]
    frames: list[StoredFrame]
    words: list[WordsReading]
    video: list[VisualReading]


_observations = TypeAdapter(list[Observation])
_words = TypeAdapter(list[WordsReading])
_video = TypeAdapter(list[VisualReading])


def _representatives(saved: list[frames.SavedFrame], times: list[float]) -> list[str]:
    """For each requested time, the id of the saved frame that stands for it (itself, or the frame it duplicated)."""
    by_index = {frames.frame_index(t): f.id for f in saved for t in (f.t, *f.duplicates)}
    if not by_index:
        return []
    last = max(by_index)
    return [by_index[min(frames.frame_index(t), last)] for t in times]


def _spread[T](items: list[T], count: int) -> list[T]:
    """At most `count` items, evenly spaced across the list."""
    if len(items) <= count:
        return items
    if count <= 0:
        return []
    return [items[int((i + 0.5) * len(items) / count)] for i in range(count)]


def limit_frames(moments: list[AlignedMoment], budget: int) -> list[AlignedMoment]:
    """Caps how many images a video can send to the model, taking from every moment before any gets seconds."""
    quota = [0] * len(moments)
    remaining = budget
    while remaining > 0:
        open_slots = [i for i, m in enumerate(moments) if quota[i] < len(m.frame_ids)]
        if not open_slots:
            break
        for i in _spread(open_slots, remaining):
            quota[i] += 1
            remaining -= 1
    return [m.model_copy(update={"frame_ids": _spread(m.frame_ids, q)}) for m, q in zip(moments, quota, strict=True)]


def build_pipeline(
    recipes: RecipeRepository,
    uploads: UploadRepository,
    storage: MediaStorage,
    artifacts: Artifacts,
    *,
    ffmpeg_path: str | None,
    max_video_seconds: int,
    max_ai_frames: int,
    ai: AiServices | None,
) -> list[Stage]:
    def load(job: ClaimedJob) -> tuple[RecipeOut, Upload]:
        recipe = recipes.get(job.owner_id, job.recipe_id)
        if recipe is None or recipe.deleted_at is not None:
            raise StageFailed("recipe_deleted", "This recipe was deleted, so processing was stopped.")
        upload_id = recipes.upload_id_for(job.owner_id, job.recipe_id)
        upload = uploads.get(upload_id) if upload_id else None
        if upload is None or upload.sha256 is None:
            raise StageFailed("video_missing", "The video for this recipe could not be found.")
        return recipe, upload

    def stage(key: str, work: Callable[[RecipeOut, Upload, Path, threading.Event], None], cloud: bool = False) -> Stage:
        def run(job: ClaimedJob, stop: threading.Event) -> None:
            recipe, upload = load(job)
            try:
                directory = artifacts.dir(upload.id)
                artifacts.pull_frames(upload.id)
                work(recipe, upload, directory, stop)
                artifacts.push_frames(upload.id)
            except (ffmpeg.MediaError, AiError) as exc:
                raise StageFailed(exc.code, exc.message) from exc
            finally:
                # The recipe can be permanently deleted while a stage is running. Leave nothing behind.
                if recipes.get(job.owner_id, job.recipe_id) is None:
                    artifacts.delete(upload.id)

        return Stage(key, run, cloud)

    def verify(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        problem = storage.verify(upload.id, upload.content_type, upload.size, upload.sha256 or "")
        if problem == "video_missing":
            raise StageFailed(problem, "The video for this recipe could not be found in storage.")
        if problem:
            raise StageFailed(problem, "The stored video no longer matches what was uploaded.")

    def prepare(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        if artifacts.read(upload.id, "media.json", ffmpeg.Prepared) and (work / "proxy.mp4").is_file():
            return
        with storage.local_copy(upload.id, work) as video:
            result = ffmpeg.prepare(ffmpeg.find_ffmpeg(ffmpeg_path), video, upload.content_type, work, max_video_seconds)
        artifacts.write(upload.id, "media.json", result)

    def ensure(upload: Upload, work: Path, name: str) -> None:
        """FFmpeg's working files live only on this machine. A job resumed on a new one has to make them again."""
        if not (work / name).is_file():
            with storage.local_copy(upload.id, work) as video:
                ffmpeg.prepare(ffmpeg.find_ffmpeg(ffmpeg_path), video, upload.content_type, work, max_video_seconds)

    def scenes(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        if artifacts.read(upload.id, "scenes.json", SceneResult):
            return
        ensure(upload, work, "proxy.mp4")
        media = artifacts.require(upload.id, "media.json", ffmpeg.Prepared)
        found = frames.detect_scenes(work / "proxy.mp4", media.duration_s)
        saved = frames.extract(work / "proxy.mp4", frames.keyframe_times(found), work / "frames", "s")
        artifacts.write(upload.id, "scenes.json", SceneResult(
            scene_starts=[s.start_s for s in found], frames=[StoredFrame(id=f.id, t=f.t) for f in saved],
        ))

    def listen(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        assert ai is not None
        if artifacts.read(upload.id, "transcript.json", Transcript):
            return
        if not artifacts.require(upload.id, "media.json", ffmpeg.Prepared).has_audio:
            raise StageFailed("no_audio", "This video has no sound. The recipe is built from what the cook says, so we need the audio.")
        ensure(upload, work, "audio.flac")
        transcript = ai.transcriber.transcribe(upload.id, work / "audio.flac", stop)
        if not transcript.words:
            raise StageFailed("no_speech", "We couldn’t hear anyone speaking in this video.")
        artifacts.write(upload.id, "transcript.json", transcript)

    def align(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        if artifacts.read(upload.id, "alignment.json", AlignmentResult):
            return
        ensure(upload, work, "proxy.mp4")
        media = artifacts.require(upload.id, "media.json", ffmpeg.Prepared)
        scene_result = artifacts.require(upload.id, "scenes.json", SceneResult)
        utterances = alignment.align(
            artifacts.require(upload.id, "transcript.json", Transcript), scene_result.scene_starts, media.duration_s
        )
        saved = frames.extract(
            work / "proxy.mp4", [t for u in utterances for t in u.frame_times], work / "frames", "f"
        )
        moments = [
            AlignedMoment(utterance=u, frame_ids=list(dict.fromkeys(_representatives(saved, u.frame_times))))
            for u in utterances
        ]
        artifacts.write(upload.id, "alignment.json", AlignmentResult(
            moments=moments, frames=[StoredFrame(id=f.id, t=f.t) for f in saved],
        ))

    def observe(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        assert ai is not None
        if artifacts.read_json(upload.id, "observations.json", _observations) is not None:
            return
        aligned = artifacts.require(upload.id, "alignment.json", AlignmentResult)
        moments = {m.utterance.id: m for m in limit_frames(aligned.moments, max_ai_frames)}
        result = ai.model.observe(
            [m.utterance for m in moments.values()],
            lambda u: [work / "frames" / f"{frame_id}.jpg" for frame_id in moments[u.id].frame_ids],
        )
        artifacts.write_json(upload.id, "observations.json", _observations, result)

    def generate(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        assert ai is not None
        if artifacts.read(upload.id, "draft.json", DraftRecipe):
            return
        aligned = artifacts.require(upload.id, "alignment.json", AlignmentResult)
        observations = artifacts.read_json(upload.id, "observations.json", _observations) or []
        draft = ai.model.draft([m.utterance for m in aligned.moments], observations)
        artifacts.write(upload.id, "draft.json", draft)

    def interpret(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        assert ai is not None
        if artifacts.read(upload.id, "andaaz.json", AndaazResult):
            return
        media = artifacts.require(upload.id, "media.json", ffmpeg.Prepared)
        scene_result = artifacts.require(upload.id, "scenes.json", SceneResult)
        aligned = artifacts.require(upload.id, "alignment.json", AlignmentResult)
        draft = artifacts.require(upload.id, "draft.json", DraftRecipe)
        utterances = [m.utterance for m in aligned.moments]
        found = phrases.detect(artifacts.require(upload.id, "transcript.json", Transcript), utterances)

        words: list[WordsReading] = []
        video: list[VisualReading] = []
        evidence: list[andaaz.MomentEvidence] = []
        saved: list[frames.SavedFrame] = []
        # A draft that isn't about cooking is rejected by validate. Don't pay to interpret it first.
        if found and draft.is_cooking:
            ensure(upload, work, "proxy.mp4")
            windows = [andaaz.window_for(m, scene_result.scene_starts, media.duration_s) for m in found]
            saved = frames.extract(work / "proxy.mp4", [t for w in windows for t in w.frame_times], work / "frames", "a")
            evidence = [
                andaaz.MomentEvidence(moment=m, window=w, frame_ids=_representatives(saved, w.frame_times))
                for m, w in zip(found, windows, strict=True)
            ]
            size = MAX_IMAGES_PER_CALL // andaaz.FRAMES_PER_MOMENT
            names = [i.name for i in draft.ingredients]
            for n in range(0, len(evidence), size):
                batch = evidence[n : n + size]
                text = andaaz.shared_text([e.moment for e in batch], utterances, names)
                # Each answer is saved as it arrives, so a retry doesn't pay for it again.
                first = f"andaaz-words-{n}.json"
                answer = artifacts.read_json(upload.id, first, _words)
                if answer is None:
                    answer = ai.model.read_words(text)
                    artifacts.write_json(upload.id, first, _words, answer)
                allowed = {e.moment.id for e in batch}
                words += [r for r in answer if r.moment_id in allowed]

                seen_key = f"andaaz-video-{n}.json"
                visual = artifacts.read_json(upload.id, seen_key, _video)
                if visual is None:
                    images = [(e.moment.id, [work / "frames" / f"{f}.jpg" for f in e.frame_ids]) for e in batch if e.frame_ids]
                    visual = ai.model.read_video(text, images) if images else []
                    artifacts.write_json(upload.id, seen_key, _video, visual)
                video += [r for r in visual if r.moment_id in allowed]

        artifacts.write(upload.id, "andaaz.json", AndaazResult(
            moments=evidence, frames=[StoredFrame(id=f.id, t=f.t) for f in saved], words=words, video=video,
        ))

    def validate(recipe: RecipeOut, upload: Upload, work: Path, stop: threading.Event) -> None:
        if recipe.status is RecipeStatus.READY:
            return
        aligned = artifacts.require(upload.id, "alignment.json", AlignmentResult)
        utterances = [m.utterance for m in aligned.moments]
        generated = build_recipe(
            recipe,
            artifacts.require(upload.id, "draft.json", DraftRecipe),
            utterances,
            artifacts.read_json(upload.id, "observations.json", _observations) or [],
        )
        found = artifacts.require(upload.id, "andaaz.json", AndaazResult)
        generated = type(generated).model_validate({
            **generated.model_dump(),
            "interpretations": andaaz.build_interpretations(found.moments, found.words, found.video, generated, utterances),
        })
        recipes.save_generated(recipe_owner(upload), generated)
        # Frames stay for the recipe page. The working copies of the video and audio are no longer needed.
        for name in ("proxy.mp4", "audio.flac"):
            (work / name).unlink(missing_ok=True)

    def recipe_owner(upload: Upload) -> str:
        return upload.owner_id

    def cloud(key: str, work: Callable) -> Stage:
        return stage(key, work, cloud=True) if ai else Stage(key, None, cloud=True)

    return [
        stage("upload", verify),
        stage("prepare", prepare),
        stage("scenes", scenes),
        cloud("listen", listen),
        stage("align", align),
        cloud("observe", observe),
        cloud("generate", generate),
        cloud("andaaz", interpret),
        stage("validate", validate),
    ]


def initial_stages(pipeline: list[Stage]) -> list[StageOut]:
    return [StageOut(key=s.key, status=StageStatus.PENDING) for s in pipeline]
