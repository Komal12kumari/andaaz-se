"""APP_MODE=free: Whisper on this machine, Strands agents on Gemini. No network and no model downloads here."""

import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from google.genai.errors import APIError
from strands.types.exceptions import ModelThrottledException

from app.ai.agents import GeminiRecipeModel
from app.ai.errors import AiError, Interrupted
from app.ai.whisper import WhisperTranscriber
from app.core.config import AppMode, Settings
from app.services.container import ConfigurationError, build_ai_services


def settings(tmp_path: Path, **values) -> Settings:
    base = dict(app_mode=AppMode.FREE, data_dir=tmp_path, gemini_api_key="k", gemini_model_id="m")
    return Settings(_env_file=None, **(base | values))


def test_free_mode_uses_whisper_and_gemini_without_aws(tmp_path, monkeypatch):
    monkeypatch.setattr("boto3.Session", lambda *a, **k: pytest.fail("free mode built an AWS session"))
    ai = build_ai_services(settings(tmp_path))
    assert isinstance(ai.transcriber, WhisperTranscriber)
    assert isinstance(ai.model, GeminiRecipeModel)


@pytest.mark.parametrize("missing", ["gemini_api_key", "gemini_model_id"])
def test_free_mode_refuses_to_start_half_configured(tmp_path, missing):
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY and GEMINI_MODEL_ID"):
        build_ai_services(settings(tmp_path, **{missing: None}))


@pytest.mark.parametrize(("error", "code"), [
    (ModelThrottledException("x"), "model_throttled"),
    (APIError(429, {}), "model_throttled"),
    (APIError(403, {}), "model_credentials"),
    (APIError(404, {}), "model_request"),
    (httpx.ConnectError("x"), "model_unreachable"),
])
def test_gemini_errors_become_messages_a_person_can_act_on(error, code):
    assert GeminiRecipeModel("k", "m")._describe(error).code == code


def test_unknown_errors_are_not_claimed():
    assert GeminiRecipeModel("k", "m")._describe(ValueError("x")) is None


class FakeWhisper:
    def __init__(self, segments):
        self.segments = segments

    def transcribe(self, audio, **options):
        assert options["word_timestamps"] is True
        return iter(self.segments), None


def segment(*words):
    return SimpleNamespace(words=[SimpleNamespace(word=w, start=s, end=e) for w, s, e in words])


def test_word_timings_are_kept(tmp_path):
    model = FakeWhisper([segment((" thoda", 1.0, 1.4), (" sa", 1.4, 1.6)), segment((" namak", 2.0, 2.5), ("  ", 2.5, 2.6))])
    t = WhisperTranscriber("tiny", tmp_path, loader=lambda *_: model).transcribe("u", tmp_path / "a.flac", threading.Event())
    assert [(w.text, w.start_s, w.end_s) for w in t.words] == [("thoda", 1.0, 1.4), ("sa", 1.4, 1.6), ("namak", 2.0, 2.5)]


def test_shutdown_interrupts_transcription(tmp_path):
    stop = threading.Event()
    stop.set()
    model = FakeWhisper([segment((" hi", 0.0, 0.2))])
    with pytest.raises(Interrupted):
        WhisperTranscriber("tiny", tmp_path, loader=lambda *_: model).transcribe("u", tmp_path / "a.flac", stop)


def test_a_model_that_cannot_load_is_explained(tmp_path):
    def loader(*_):
        raise OSError("offline")

    with pytest.raises(AiError) as caught:
        WhisperTranscriber("tiny", tmp_path, loader=loader).transcribe("u", tmp_path / "a.flac", threading.Event())
    assert caught.value.code == "speech_model_unavailable"
