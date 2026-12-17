"""Phase 7: the recipe assistant, pan photo comparison, guided-cooking progress and the daily ceilings."""

import base64
import json

import cv2
import numpy as np
import pytest

from app.ai.kitchen import NOT_IN_RECIPE, _jpeg_size, reference_frame_id, safe_jpeg
from app.core.config import AppMode
from app.core.errors import AppError
from app.models.recipe import Spoken, Step
from tests.test_pipeline import API, app_for, aws, process, session, upload, video  # noqa: F401


def jpeg(width=64, height=48) -> bytes:
    ok, data = cv2.imencode(".jpg", np.full((height, width, 3), 180, np.uint8))
    assert ok
    return data.tobytes()


def with_exif(data: bytes, payload: bytes) -> bytes:
    body = b"Exif\0\0" + payload
    return data[:2] + b"\xff\xe1" + (len(body) + 2).to_bytes(2, "big") + body + data[2:]


@pytest.fixture
def cooked(tmp_path, video, aws):  # noqa: F811
    """A recipe generated from a video, in aws mode against the fake AWS."""
    with app_for(tmp_path, AppMode.AWS, ai_daily_questions=3, ai_daily_photos=2) as client:
        auth = session(client)
        job = process(client, auth, upload(client, auth, video))
        assert job["status"] == "succeeded", job
        yield client, auth, f"{API}/recipes/{job['recipe_id']}", aws


def ask(client, auth, url, question="What goes in first?"):
    return client.post(f"{url}/chat", headers=auth, json={"question": question})


def compare(client, auth, url, data=None, step=1, content_type="image/jpeg"):
    return client.post(f"{url}/compare?step={step}", headers={**auth, "Content-Type": content_type},
                       content=jpeg() if data is None else data)


# --- assistant


def test_the_answer_keeps_what_was_said_and_loses_what_wasnt(cooked):
    client, auth, url, _ = cooked
    data = ask(client, auth, url).json()["data"]
    assert data["engine"] == "bedrock"
    assert data["text"] == "Add the ghee first, two spoons of it. Then fry it for [time not stated] with [amount not stated] of sugar."


def test_citations_of_steps_that_dont_exist_are_dropped(cooked):
    client, auth, url, _ = cooked
    assert ask(client, auth, url).json()["data"]["step_orders"] == [1]


def test_the_model_is_given_this_recipe_and_the_question(cooked):
    client, auth, url, fake = cooked
    ask(client, auth, url, "kitna ghee?")
    document = json.loads(fake.converse_requests[-1]["messages"][0]["content"][0]["text"])
    assert document["question"] == "kitna ghee?"
    assert document["recipe"]["title"] == "Cheeni wala ghee"


def test_unanswerable_questions_get_the_fixed_reply(cooked):
    client, auth, url, fake = cooked
    fake.tool_outputs["RecipeAnswer"] = {"answered": False, "answer": "Usually people use 200 g.", "step_orders": [1]}
    assert ask(client, auth, url).json()["data"] == {"text": NOT_IN_RECIPE, "step_orders": [], "engine": "bedrock"}


def test_a_food_safety_claim_is_removed(cooked):
    client, auth, url, fake = cooked
    fake.tool_outputs["RecipeAnswer"] = {"answered": True, "answer": "Add the ghee first. After that it is safe to eat.", "step_orders": [1]}
    assert ask(client, auth, url).json()["data"]["text"] == "Add the ghee first."


def test_what_the_family_recorded_can_be_repeated(cooked):
    client, auth, url, fake = cooked
    item = client.get(url, headers=auth).json()["data"]["interpretations"][0]
    client.post(f"{url}/confirm-measurement", headers=auth,
                json={"interpretation_id": item["id"], "status": "corrected", "value": "3 tablespoons"})
    fake.tool_outputs["RecipeAnswer"] = {"answered": True, "answer": "Your family uses 3 tablespoons.", "step_orders": [2]}
    assert ask(client, auth, url).json()["data"]["text"] == "Your family uses 3 tablespoons."


def test_a_bedrock_failure_is_an_error_and_not_a_text_search_answer(cooked):
    client, auth, url, fake = cooked
    fake.bedrock_error = "AccessDeniedException"
    r = ask(client, auth, url)
    assert r.status_code == 502
    assert "123456789012" not in r.text


def test_questions_stop_at_the_daily_limit_before_calling_the_model(cooked):
    client, auth, url, fake = cooked
    assert [ask(client, auth, url).status_code for _ in range(3)] == [200, 200, 200]
    before = fake.calls.count("bedrock:Converse")
    r = ask(client, auth, url)
    assert (r.status_code, r.json()["error"]["code"]) == (429, "daily_limit")
    assert fake.calls.count("bedrock:Converse") == before


def test_someone_elses_recipe_is_a_404(cooked):
    client, _, url, _ = cooked
    stranger = session(client)
    assert ask(client, stranger, url).status_code == 404
    assert compare(client, stranger, url).status_code == 404


# --- photo comparison


def test_a_photo_is_compared_with_a_frame_from_that_step(cooked):
    client, auth, url, fake = cooked
    r = compare(client, auth, url)
    assert r.status_code == 200, r.text
    assert r.json()["data"] == {
        "verdict": "looks_different",
        "similar": ["Both are in the same kind of light."],
        "different": ["The video frame is blue and your pan is paler."],
        "suggestion": "Give it a little longer and compare the colour again.",
    }
    content = fake.converse_requests[-1]["messages"][0]["content"]
    assert len([b for b in content if "image" in b]) == 2


def test_location_and_other_metadata_never_leave_the_server(cooked):
    client, auth, url, fake = cooked
    assert compare(client, auth, url, with_exif(jpeg(), b"GPS 28.6139N 77.2090E")).status_code == 200
    photo = [b for b in fake.converse_requests[-1]["messages"][0]["content"] if "image" in b][1]
    sent = base64.b64decode(photo["image"]["source"]["bytes"])
    assert b"GPS" not in sent and b"Exif" not in sent


@pytest.mark.parametrize("data,content_type,status", [
    (b"not a photo", "image/jpeg", 415),
    (b"\x89PNG\r\n", "image/png", 415),
    (b"\xff\xd8" + b"\0" * (5 * 1024 * 1024), "image/jpeg", 413),
], ids=["not-jpeg", "png", "too-big"])
def test_bad_photos_are_refused_without_spending_anything(cooked, data, content_type, status):
    client, auth, url, fake = cooked
    before = fake.calls.count("bedrock:Converse")
    assert compare(client, auth, url, data, content_type=content_type).status_code == status
    assert fake.calls.count("bedrock:Converse") == before


def test_unknown_step(cooked):
    client, auth, url, _ = cooked
    assert compare(client, auth, url, step=42).status_code == 404


def test_samples_have_no_frames_to_compare_with(cooked):
    client, auth, _, _ = cooked
    r = compare(client, auth, f"{API}/recipes/gajar-ka-halwa")
    assert (r.status_code, r.json()["error"]["code"]) == (409, "no_reference")


def test_photos_have_their_own_daily_limit(cooked):
    client, auth, url, _ = cooked
    assert [compare(client, auth, url).status_code for _ in range(3)] == [200, 200, 429]


def test_demo_mode_says_photo_checks_are_off(tmp_path):
    with app_for(tmp_path, AppMode.DEMO) as client:
        auth = session(client)
        r = compare(client, auth, f"{API}/recipes/gajar-ka-halwa")
        assert (r.status_code, r.json()["error"]["code"]) == (501, "ai_unavailable")


def test_oversized_dimensions_are_refused_from_the_header_alone():
    bomb = bytearray(jpeg())
    i = bomb.index(b"\xff\xc0")
    bomb[i + 5 : i + 9] = (60000).to_bytes(2, "big") * 2
    assert _jpeg_size(bytes(bomb)) == (60000, 60000)
    with pytest.raises(AppError) as caught:
        safe_jpeg(bytes(bomb))
    assert caught.value.code == "photo_too_large"


def test_large_photos_are_scaled_down():
    assert _jpeg_size(safe_jpeg(jpeg(3000, 1500))) == (1024, 512)


def test_the_reference_frame_is_the_last_one_inside_the_step():
    step = Step(order=2, instruction="x", start_s=10, end_s=20, spoken=Spoken(hinglish="", hindi="", english=""))
    frames = [("s00050", 5.0), ("f00120", 12.0), ("f00190", 19.0), ("s00300", 30.0)]
    assert reference_frame_id(frames, step) == "f00190"
    assert reference_frame_id([("s00050", 5.0)], step) is None


# --- guided cooking


def test_the_place_in_guided_cooking_is_saved_and_cleared(tmp_path):
    with app_for(tmp_path, AppMode.DEMO) as client:
        auth = session(client)
        url = f"{API}/recipes/gajar-ka-halwa"
        assert client.get(url, headers=auth).json()["data"]["cooking_step"] is None
        assert client.post(f"{url}/cooking", headers=auth, json={"step": 4}).json()["data"]["cooking_step"] == 4
        assert client.get(url, headers=auth).json()["data"]["cooking_step"] == 4
        assert client.post(f"{url}/cooking", headers=auth, json={"step": None}).json()["data"]["cooking_step"] is None


@pytest.mark.parametrize("step", [0, 8, "three"])
def test_a_step_that_doesnt_exist_cant_be_saved(tmp_path, step):
    with app_for(tmp_path, AppMode.DEMO) as client:
        auth = session(client)
        r = client.post(f"{API}/recipes/gajar-ka-halwa/cooking", headers=auth, json={"step": step})
        assert r.status_code == 422


def test_cooking_progress_is_private(tmp_path):
    with app_for(tmp_path, AppMode.DEMO) as client:
        a, b = session(client), session(client)
        client.post(f"{API}/recipes/gajar-ka-halwa/cooking", headers=a, json={"step": 3})
        assert client.get(f"{API}/recipes/gajar-ka-halwa", headers=b).json()["data"]["cooking_step"] is None


# --- video ceiling


def test_video_processing_stops_at_the_daily_limit(tmp_path, video, aws):  # noqa: F811
    with app_for(tmp_path, AppMode.AWS, ai_daily_videos=1) as client:
        auth = session(client)
        assert process(client, auth, upload(client, auth, video))["status"] == "succeeded"
        calls = len(aws.calls)
        r = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": upload(client, auth, video)})
        assert (r.status_code, r.json()["error"]["code"]) == (429, "daily_limit")
        assert len(aws.calls) == calls


def test_the_server_wide_ceiling_applies_across_people(tmp_path, video, aws):  # noqa: F811
    with app_for(tmp_path, AppMode.AWS, ai_daily_videos_total=1) as client:
        first = session(client)
        assert process(client, first, upload(client, first, video))["status"] == "succeeded"
        second = session(client)
        r = client.post(f"{API}/jobs", headers=second, json={"recipe_id": upload(client, second, video)})
        assert r.status_code == 429
