"""Speech to timed words, with Amazon Transcribe.

Transcribe reads its input from S3, so the extracted audio (never the video) is staged in the private
bucket for the duration of the job and deleted afterwards, together with the output and the job record.
"""

import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Protocol

from botocore.exceptions import BotoCoreError, ClientError

from app.ai.errors import AiError, Interrupted, describe_aws_error
from app.media.alignment import Transcript, Word

logger = logging.getLogger(__name__)

PREFIX = "virasat-transcribe"


class Transcriber(Protocol):
    def transcribe(self, upload_id: str, audio: Path, stop: threading.Event) -> Transcript: ...


def parse(document: dict[str, Any]) -> Transcript:
    """Reads the word timings out of a Transcribe result document. Punctuation is attached to the word before it."""
    words: list[Word] = []
    for item in document["results"]["items"]:
        content = item["alternatives"][0]["content"]
        if item.get("type") == "punctuation":
            if words:
                words[-1].text += content
        else:
            words.append(Word(text=content, start_s=float(item["start_time"]), end_s=float(item["end_time"])))
    return Transcript(words=words)


class AmazonTranscriber:
    def __init__(self, s3: Any, transcribe: Any, bucket: str, languages: list[str],
                 poll_seconds: float = 5.0, timeout_seconds: float = 900.0):
        self.s3 = s3
        self.client = transcribe
        self.bucket = bucket
        self.languages = languages
        self.poll_seconds = poll_seconds
        self.timeout_seconds = timeout_seconds

    def transcribe(self, upload_id: str, audio: Path, stop: threading.Event) -> Transcript:
        # Derived from the upload, so a retry or a restart finds the job already running instead of paying twice.
        name = f"virasat-{upload_id}"
        audio_key = f"{PREFIX}/{upload_id}/audio.flac"
        output_key = f"{PREFIX}/{upload_id}/transcript.json"
        try:
            status = self._status(name)
            if status == "FAILED":
                self.client.delete_transcription_job(TranscriptionJobName=name)
                status = None
            if status is None:
                with audio.open("rb") as body:
                    self.s3.put_object(Bucket=self.bucket, Key=audio_key, Body=body, ContentType="audio/flac")
                self._start(name, audio_key, output_key)
            self._wait(name, stop)
            response = self.s3.get_object(Bucket=self.bucket, Key=output_key)
            transcript = parse(json.loads(response["Body"].read()))
        except Interrupted:
            raise  # the job keeps running at AWS and is picked up again after the restart
        except (ClientError, BotoCoreError) as exc:
            self._clean_up(name, audio_key, output_key)
            raise describe_aws_error(exc, "Amazon Transcribe") from exc
        except AiError:
            self._clean_up(name, audio_key, output_key)
            raise
        self._clean_up(name, audio_key, output_key)
        return transcript

    def _status(self, name: str) -> str | None:
        try:
            job = self.client.get_transcription_job(TranscriptionJobName=name)
        except ClientError as exc:
            # Transcribe reports a missing job as BadRequestException rather than NotFoundException.
            error = exc.response["Error"]
            if error["Code"] == "NotFoundException" or (
                error["Code"] == "BadRequestException" and "couldn't be found" in error.get("Message", "")
            ):
                return None
            raise
        return job["TranscriptionJob"]["TranscriptionJobStatus"]

    def _start(self, name: str, audio_key: str, output_key: str) -> None:
        request: dict[str, Any] = {
            "TranscriptionJobName": name,
            "Media": {"MediaFileUri": f"s3://{self.bucket}/{audio_key}"},
            "MediaFormat": "flac",
            "OutputBucketName": self.bucket,
            "OutputKey": output_key,
        }
        if len(self.languages) == 1:
            request["LanguageCode"] = self.languages[0]
        else:
            # Cooking speech switches between Hindi and English mid-sentence.
            request["IdentifyMultipleLanguages"] = True
            request["LanguageOptions"] = self.languages
        try:
            self.client.start_transcription_job(**request)
        except ClientError as exc:
            if exc.response["Error"]["Code"] != "ConflictException":
                raise

    def _wait(self, name: str, stop: threading.Event) -> None:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            status = self._status(name)
            if status == "COMPLETED":
                return
            if status == "FAILED" or status is None:
                raise AiError("transcription_failed", "Amazon Transcribe couldn’t transcribe the audio in this video.")
            if time.monotonic() > deadline:
                raise AiError("transcription_timeout", "Transcription is taking longer than expected. You can retry in a few minutes.")
            if stop.wait(self.poll_seconds):
                raise Interrupted

    def _clean_up(self, name: str, audio_key: str, output_key: str) -> None:
        steps = [
            lambda: self.s3.delete_object(Bucket=self.bucket, Key=audio_key),
            lambda: self.s3.delete_object(Bucket=self.bucket, Key=output_key),
            lambda: self.client.delete_transcription_job(TranscriptionJobName=name),
        ]
        for step in steps:
            try:
                step()
            except (ClientError, BotoCoreError) as exc:
                # Best effort. The bucket's lifecycle rule removes anything left behind within a day.
                logger.warning("Transcribe cleanup step failed: %s", type(exc).__name__)
