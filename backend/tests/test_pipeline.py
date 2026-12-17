"""The whole pipeline over HTTP: real FFmpeg, OpenCV, PySceneDetect, boto3 and Strands.

AWS endpoints are served by tests/fake_aws.py, so nothing here needs credentials or costs money.
"""

import json
import time
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.ai.agents import batches
from app.ai.transcribe import parse
from app.core.config import AppMode, Settings
from app.main import create_app
from app.media.alignment import Utterance
from app.services.container import ConfigurationError, build_ai_services
from app.workflows.pipeline import AlignedMoment, limit_frames
from tests.fake_aws import FakeAws, TRANSCRIPT
from tests.media_factory import colours

API = "/api/v1"


@pytest.fixture
def aws(monkeypatch):
    fake = FakeAws().start()
    for key in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK"):
        monkeypatch.delenv(key, raising=False)
    for key, value in fake.env().items():
        monkeypatch.setenv(key, value)
    yield fake
    fake.stop()


def settings_for(tmp_path, mode: AppMode, **overrides) -> Settings:
    values = dict(
        app_mode=mode, data_dir=tmp_path / "data", aws_region="ap-south-1", s3_media_bucket="test-bucket",
        bedrock_model_id="test.model-v1", transcribe_poll_seconds=0.05,
    )
    return Settings(_env_file=None, **(values | overrides))


@contextmanager
def app_for(tmp_path, mode: AppMode, **overrides):
    with TestClient(create_app(settings_for(tmp_path, mode, **overrides))) as client:
        yield client


def session(client) -> dict:
    token = client.post(f"{API}/session").json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def upload(client, auth, path) -> str:
    data = path.read_bytes()
    target = client.post(f"{API}/uploads/presign", headers=auth, json={
        "filename": path.name, "content_type": "video/mp4", "size": len(data),
    }).json()["data"]
    assert client.put(target["url"], content=data).status_code == 200
    return client.post(f"{API}/recipes", headers=auth, json={
        "upload_id": target["upload_id"], "title": "Cheeni wala ghee", "cook_name": "Kamla", "cook_relation": "Nani",
        "language": "Hinglish", "cuisine": "North Indian", "consent": True,
    }).json()["data"]["id"]


def wait(client, auth, job_id: str) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = client.get(f"{API}/jobs/{job_id}", headers=auth).json()["data"]
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def process(client, auth, recipe_id: str) -> dict:
    r = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": recipe_id})
    assert r.status_code == 201, r.text
    return wait(client, auth, r.json()["data"]["id"])


def retry(client, auth, job_id: str) -> dict:
    r = client.post(f"{API}/jobs/{job_id}/retry", headers=auth)
    assert r.status_code == 200, r.text
    return wait(client, auth, job_id)


def statuses(job) -> dict:
    return {s["key"]: s["status"] for s in job["stages"]}


@pytest.fixture
def video(tmp_path):
    return colours(tmp_path / "cooking.mp4", [("red", 4), ("blue", 5)])


# --- demo mode


def test_demo_mode_does_the_local_work_and_stops_before_anything_leaves_the_machine(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.DEMO) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        job = process(client, auth, recipe_id)

        assert job["status"] == "blocked"
        assert statuses(job) == {
            "upload": "done", "prepare": "done", "scenes": "done", "listen": "unavailable",
            "align": "pending", "observe": "pending", "generate": "pending", "andaaz": "pending", "validate": "pending",
        }
        frames = client.get(f"{API}/recipes/{recipe_id}/frames", headers=auth).json()["data"]
        assert [round(f["t"]) for f in frames] == [0, 4]
        image = client.get(frames[0]["url"])
        assert image.status_code == 200
        assert image.headers["content-type"] == "image/jpeg"
    assert aws.calls == []


def test_demo_mode_builds_no_aws_clients(tmp_path):
    assert build_ai_services(settings_for(tmp_path, AppMode.DEMO)) is None


@pytest.mark.parametrize("missing", ["aws_region", "s3_media_bucket", "bedrock_model_id"])
def test_aws_mode_refuses_to_start_half_configured(tmp_path, missing):
    with pytest.raises(ConfigurationError, match=missing.upper()):
        build_ai_services(settings_for(tmp_path, AppMode.AWS, **{missing: None}))


def test_a_job_started_in_demo_mode_is_not_sent_to_aws_after_switching_modes(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.DEMO) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))

    with app_for(tmp_path, AppMode.AWS) as client:
        container = client.app.state.container
        # As if the server had stopped before the job ran: it is picked up automatically on start.
        with container.jobs.db.tx(write=True) as c:
            c.execute("UPDATE jobs SET status = 'queued'")
        assert wait(client, auth, job["id"])["status"] == "blocked"
        assert aws.calls == []

        # Pressing "continue" is the user's decision to use AI, and only then does it run.
        assert retry(client, auth, job["id"])["status"] == "succeeded"
        assert "bedrock:Converse" in aws.calls


# --- the full run


def test_video_becomes_a_grounded_recipe(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        job = process(client, auth, recipe_id)
        assert job["status"] == "succeeded", job
        assert set(statuses(job).values()) == {"done"}

        recipe = client.get(f"{API}/recipes/{recipe_id}", headers=auth).json()["data"]

    assert recipe["status"] == "ready"
    assert recipe["is_demo"] is False
    assert recipe["title"] == "Cheeni wala ghee"

    ghee, sugar = recipe["ingredients"]
    assert (ghee["quantity"], ghee["source"]) == ("दो चम्मच", "spoken")
    assert (sugar["quantity"], sugar["source"]) == (None, "unknown"), "a hallucinated quantity reached the recipe"

    first, second = recipe["steps"]
    assert (first["start_s"], first["end_s"]) == (1.0, 2.6)
    assert (second["start_s"], second["end_s"]) == (5.0, 6.9)
    assert second["spoken"]["hindi"] == "अब इतनी चीनी डालो।"
    assert second["observed"] == "A blue screen fills the frame."
    assert second["timer_minutes"] is None, "a timer nobody mentioned reached the recipe"


def test_what_is_sent_to_aws(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        assert process(client, auth, upload(client, auth, video))["status"] == "succeeded"

    assert aws.calls.count("transcribe:StartTranscriptionJob") == 1
    # One look at the frames, one to write the recipe, and the Andaaz Engine's pair.
    assert aws.calls.count("bedrock:Converse") == 4

    observe, draft, _, _ = aws.converse_requests
    images = [b for b in observe["messages"][0]["content"] if "image" in b]
    assert 1 <= len(images) <= 10
    assert not [b for b in draft["messages"][0]["content"] if "image" in b]
    # Neither agent is given anything it could act with: the only tool is the output schema.
    assert [t["toolSpec"]["name"] for t in observe["toolConfig"]["tools"]] == ["Observations"]
    assert [t["toolSpec"]["name"] for t in draft["toolConfig"]["tools"]] == ["DraftRecipe"]


def test_nothing_is_left_in_aws_or_in_working_files(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        assert process(client, auth, upload(client, auth, video))["status"] == "succeeded"

    assert aws.objects == {}
    assert aws.jobs == {}
    [work] = (tmp_path / "data" / "work").iterdir()
    assert not (work / "proxy.mp4").exists()
    assert not (work / "audio.flac").exists()
    assert list((work / "frames").glob("*.jpg"))


def test_deleting_forever_removes_everything_derived_from_the_video(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        process(client, auth, recipe_id)
        frame_url = client.get(f"{API}/recipes/{recipe_id}/frames", headers=auth).json()["data"][0]["url"]

        client.delete(f"{API}/recipes/{recipe_id}", headers=auth)
        assert client.delete(f"{API}/recipes/{recipe_id}?permanent=true", headers=auth).status_code == 200
        assert client.get(frame_url).status_code == 404
    assert list((tmp_path / "data" / "work").iterdir()) == []


def test_family_edits_made_before_generation_survive_it(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        client.patch(f"{API}/recipes/{recipe_id}", headers=auth, json={"summary": "Nani's words, not the model's."})
        process(client, auth, recipe_id)
        recipe = client.get(f"{API}/recipes/{recipe_id}", headers=auth).json()["data"]
    assert recipe["summary"] == "Nani's words, not the model's."


def test_a_finished_recipe_cannot_be_processed_again(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        process(client, auth, recipe_id)
        r = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": recipe_id})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "already_generated"


# --- failures


def test_a_bedrock_failure_is_reported_and_retry_does_not_repeat_transcription(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        recipe_id = upload(client, auth, video)
        aws.bedrock_error = "AccessDeniedException"
        job = process(client, auth, recipe_id)

        assert job["status"] == "failed"
        assert statuses(job)["observe"] == "failed"
        assert job["error"]["code"] == "aws_access_denied"
        assert "123456789012" not in job["error"]["message"]
        recipe = client.get(f"{API}/recipes/{recipe_id}", headers=auth).json()["data"]
        assert recipe["status"] == "draft" and recipe["steps"] == [], "a failure must not produce a recipe"

        assert retry(client, auth, job["id"])["status"] == "succeeded"
    assert aws.calls.count("transcribe:StartTranscriptionJob") == 1


def test_no_speech(tmp_path, video, aws):
    aws.transcript = {"results": {"items": []}}
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
    assert job["error"]["code"] == "no_speech"
    assert "bedrock:Converse" not in aws.calls


def test_no_audio_track_is_caught_before_calling_aws(tmp_path, aws):
    silent = colours(tmp_path / "silent.mp4", [("red", 3)], audio=False)
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, silent))
    assert job["error"]["code"] == "no_audio"
    assert aws.calls == []


def test_too_long_is_caught_before_calling_aws(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS, max_video_duration_seconds=5) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
    assert statuses(job)["prepare"] == "failed"
    assert job["error"]["code"] == "video_too_long"
    assert aws.calls == []


def test_not_a_cooking_video(tmp_path, video, aws):
    aws.tool_outputs["DraftRecipe"] = {"is_cooking": False, "summary": "", "ingredients": [], "steps": []}
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
    assert statuses(job)["validate"] == "failed"
    assert job["error"]["code"] == "not_cooking"


# --- units around the SDK calls


def test_parse_transcribe_output_attaches_punctuation():
    words = parse(TRANSCRIPT).words
    assert [w.text for w in words[:4]] == ["दो", "चम्मच", "घी", "डालो।"]
    assert (words[0].start_s, words[0].end_s) == (1.0, 1.3)


def moment(n: int, frames: int) -> AlignedMoment:
    u = Utterance(id=f"u{n:03d}", text="x", start_s=n, end_s=n + 1, window_start_s=n, window_end_s=n + 1,
                  anchors=[], frame_times=[])
    return AlignedMoment(utterance=u, frame_ids=[f"f{n}-{i}" for i in range(frames)])


def test_frame_budget_is_shared_between_moments():
    limited = limit_frames([moment(i, 5) for i in range(10)], budget=20)
    assert [len(m.frame_ids) for m in limited] == [2] * 10


def test_frame_budget_smaller_than_the_number_of_moments():
    limited = limit_frames([moment(i, 3) for i in range(40)], budget=10)
    assert sum(len(m.frame_ids) for m in limited) == 10


def test_model_calls_respect_the_image_limit(tmp_path):
    moments = [moment(i, 5) for i in range(11)]
    frames = {m.utterance.id: [tmp_path / f for f in m.frame_ids] for m in moments}
    grouped = batches([m.utterance for m in moments], lambda u: frames[u.id])
    assert [sum(len(p) for _, p in b) for b in grouped] == [20, 20, 15]


# --- the setup checker


def test_check_aws_passes_against_a_working_setup(tmp_path, aws, capsys):
    from app.check_aws import run

    assert run(settings_for(tmp_path, AppMode.AWS), with_model=True)
    out = capsys.readouterr().out
    assert out.count("  ok    ") == 6 and "FAIL" not in out


def test_check_aws_names_the_step_that_is_broken(tmp_path, aws, capsys):
    from app.check_aws import run

    aws.bedrock_error = "AccessDeniedException"
    assert not run(settings_for(tmp_path, AppMode.AWS), with_model=True)
    out = capsys.readouterr().out
    assert out.count("FAIL") == 1 and "denied access to Amazon Bedrock" in out


def test_check_aws_makes_no_model_calls_unless_asked(tmp_path, aws):
    from app.check_aws import run

    assert run(settings_for(tmp_path, AppMode.AWS), with_model=False)
    assert "bedrock:Converse" not in aws.calls


# The Andaaz Engine, through the real pipeline, boto3 and Strands. Model output is canned (fake_aws.py).


def generated(tmp_path, video, aws):
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
        assert job["status"] == "succeeded", job
        recipe_id = job["recipe_id"]
        recipe = client.get(f"/api/v1/recipes/{recipe_id}", headers=auth).json()["data"]
        frames = client.get(f"/api/v1/recipes/{recipe_id}/frames", headers=auth).json()["data"]
        images = {f["id"]: client.get(f["url"]).status_code for f in frames}
    return recipe, images


def test_a_vague_phrase_becomes_a_moment_with_frames_and_two_readings(tmp_path, video, aws):
    recipe, images = generated(tmp_path, video, aws)
    [item] = recipe["interpretations"]
    assert (item["phrase"], item["kind"], item["ingredient_names"]) == ("इतनी", "quantity", ["Sugar"])
    assert item["original_instruction"] == "अब इतनी चीनी डालो।"
    assert 5.3 <= item["timestamp"] <= 5.4
    assert item["estimated_quantity"] == "One heaped scoop from a small steel spoon"
    assert "don't say which" in item["transcript_only"]["understanding"]
    assert item["evidence_frames"]
    assert all(images.get(frame_id) == 200 for frame_id in item["evidence_frames"])


def test_an_amount_the_model_slips_into_its_explanation_never_reaches_the_api(tmp_path, video, aws):
    recipe, _ = generated(tmp_path, video, aws)
    [item] = recipe["interpretations"]
    assert "100 grams" not in json.dumps(recipe)
    assert "[amount not stated]" in item["reasoning_summary"]
    assert item["measurement_withheld"] is True


def test_the_two_readings_are_given_the_same_words_and_differ_only_by_the_frames(tmp_path, video, aws):
    generated(tmp_path, video, aws)
    words, seen = aws.converse_requests[2:]
    assert [t["toolSpec"]["name"] for t in words["toolConfig"]["tools"]] == ["WordsReadings"]
    assert [t["toolSpec"]["name"] for t in seen["toolConfig"]["tools"]] == ["VisualReadings"]
    words_content, seen_content = words["messages"][0]["content"], seen["messages"][0]["content"]
    assert words_content == seen_content[:1]
    assert not [b for b in words_content if "image" in b]
    assert [b for b in seen_content if "image" in b]
    # Nothing the earlier vision pass wrote may leak into the words-only call.
    assert "screen fills the frame" not in json.dumps(words["messages"])


def test_a_video_with_no_vague_phrases_costs_no_extra_model_calls(tmp_path, video, aws):
    from tests.fake_aws import punctuation, word
    aws.transcript = {"results": {"items": [
        word("दो", 1.0, 1.3), word("चम्मच", 1.35, 1.8), word("घी", 1.85, 2.1), word("डालो", 2.15, 2.6), punctuation("।"),
        word("अब", 5.0, 5.3), word("चीनी", 5.85, 6.3), word("डालो", 6.35, 6.9), punctuation("।"),
    ]}}
    recipe, _ = generated(tmp_path, video, aws)
    assert recipe["interpretations"] == []
    assert aws.calls.count("bedrock:Converse") == 2


@pytest.mark.parametrize("lost", ["audio.flac", "proxy.mp4"])
def test_a_job_resumed_without_its_working_files_makes_them_again(tmp_path, video, aws, monkeypatch, lost):
    """The server was replaced between `prepare` finishing and the next stage running."""
    from app.services.artifacts import Artifacts

    original = Artifacts.pull_frames
    calls = []

    def lose_the_file(self, upload_id):
        calls.append(upload_id)
        if len(calls) == 4:  # upload, prepare, scenes have run; listen is about to
            (self.root / upload_id / lost).unlink()
        original(self, upload_id)

    monkeypatch.setattr(Artifacts, "pull_frames", lose_the_file)
    with app_for(tmp_path, AppMode.AWS) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
    assert len(calls) >= 4
    assert job["status"] == "succeeded", job
