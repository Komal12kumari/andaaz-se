"""Speech to timed words on this machine, with Whisper. Used by APP_MODE=free. The audio is not sent anywhere."""

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from app.ai.errors import AiError, Interrupted
from app.media.alignment import Transcript, Word

logger = logging.getLogger(__name__)


def load_model(name: str, directory: Path) -> Any:
    from faster_whisper import WhisperModel

    return WhisperModel(name, device="cpu", compute_type="int8", download_root=str(directory))


class WhisperTranscriber:
    def __init__(self, name: str, directory: Path, loader: Callable[[str, Path], Any] = load_model):
        self.name = name
        self.directory = directory
        self.loader = loader
        self._model: Any = None

    def transcribe(self, upload_id: str, audio: Path, stop: threading.Event) -> Transcript:
        if self._model is None:
            try:
                self._model = self.loader(self.name, self.directory)
            except Exception as exc:
                logger.error("Whisper model failed to load: %s", type(exc).__name__)
                raise AiError("speech_model_unavailable", "The speech model couldn’t be loaded. It is downloaded once on first use, so check the internet connection and retry.") from exc
        words: list[Word] = []
        try:
            segments, _ = self._model.transcribe(
                str(audio), word_timestamps=True, vad_filter=True, multilingual=True, condition_on_previous_text=False,
            )
            for segment in segments:
                if stop.is_set():
                    raise Interrupted
                for word in segment.words or []:
                    text = word.word.strip()
                    if text:
                        words.append(Word(text=text, start_s=float(word.start), end_s=float(word.end)))
        except Interrupted:
            raise
        except Exception as exc:
            logger.error("Whisper raised %s", type(exc).__name__)
            raise AiError("transcription_failed", "The audio in this video couldn’t be transcribed. You can retry.") from exc
        return Transcript(words=words)
