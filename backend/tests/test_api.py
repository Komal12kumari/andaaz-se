"""Endpoint tests against the real app: real SQLite, real files, real background worker."""

import time
from urllib.parse import parse_qs, urlencode, urlparse

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppMode, Settings
from app.main import create_app
from app.services.container import ConfigurationError
from tests.media_factory import tiny_webm_bytes

API = "/api/v1"
WEBM = tiny_webm_bytes()
MP4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 512
HALWA = f"{API}/recipes/gajar-ka-halwa"


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, data_dir=tmp_path / "data", public_api_url="http://testserver", max_upload_mb=1)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as c:
        yield c


def new_session(client) -> dict[str, str]:
    r = client.post(f"{API}/session")
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['data']['token']}"}


@pytest.fixture
def auth(client):
    return new_session(client)


def presign(client, auth, data=WEBM, name="dadi.webm", content_type="video/webm"):
    return client.post(
        f"{API}/uploads/presign", headers=auth,
        json={"filename": name, "content_type": content_type, "size": len(data)},
    )


def upload(client, auth, data=WEBM, name="dadi.webm", content_type="video/webm") -> str:
    target = presign(client, auth, data, name, content_type).json()["data"]
    assert client.put(target["url"], content=data, headers=target["headers"]).status_code == 200
    return target["upload_id"]


def recipe_body(upload_id: str, **changes) -> dict:
    return {
        "upload_id": upload_id, "title": "Nani's kheer", "cook_name": "Shanta", "cook_relation": "Nani",
        "language": "Hindi", "cuisine": "North Indian", "family_story": "Every birthday.", "consent": True,
        **changes,
    }


def draft(client, auth) -> str:
    r = client.post(f"{API}/recipes", headers=auth, json=recipe_body(upload(client, auth)))
    assert r.status_code == 201
    return r.json()["data"]["id"]


def wait_for(client, auth, job_id: str) -> dict:
    deadline = time.time() + 10
    while time.time() < deadline:
        job = client.get(f"{API}/jobs/{job_id}", headers=auth).json()["data"]
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.05)
    pytest.fail("job did not finish")


def media_files(settings) -> list[str]:
    return sorted(p.name for p in (settings.data_dir / "media").iterdir())


# --- sessions and authentication


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/recipes"), ("POST", "/recipes"), ("GET", "/recipes/gajar-ka-halwa"),
        ("PATCH", "/recipes/gajar-ka-halwa"), ("DELETE", "/recipes/gajar-ka-halwa"),
        ("POST", "/recipes/gajar-ka-halwa/favorite"), ("POST", "/recipes/gajar-ka-halwa/checklist"),
        ("POST", "/recipes/gajar-ka-halwa/confirm-measurement"), ("POST", "/recipes/gajar-ka-halwa/chat"),
        ("POST", "/recipes/gajar-ka-halwa/compare?step=1"), ("GET", "/recipes/gajar-ka-halwa/video"),
        ("POST", "/uploads/presign"), ("GET", "/jobs"), ("POST", "/jobs"), ("GET", "/jobs/x"),
        ("POST", "/jobs/x/retry"), ("GET", "/collections"), ("POST", "/collections"), ("DELETE", "/collections/x"),
        ("PUT", "/collections/x/recipes/y"), ("DELETE", "/collections/x/recipes/y"),
    ],
)
def test_private_endpoints_require_a_session(client, method, path):
    r = client.request(method, API + path, json={})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize("token", ["garbage", "abc.def", "0" * 32 + "." + "0" * 64])
def test_forged_tokens_are_rejected(client, token):
    assert client.get(f"{API}/recipes", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_new_session_gets_the_six_samples(client, auth):
    recipes = client.get(f"{API}/recipes", headers=auth).json()["data"]
    assert [r["id"] for r in recipes] == [
        "gajar-ka-halwa", "sarson-ka-saag", "makki-ki-roti", "moong-dal-halwa", "gond-ke-laddu", "masala-chai",
    ]
    assert all(r["is_demo"] and r["status"] == "ready" and not r["has_video"] for r in recipes)


def test_samples_endpoint_is_public(client):
    r = client.get(f"{API}/samples")
    assert r.status_code == 200
    assert len(r.json()["data"]) == 6


# --- data isolation


def test_edits_to_a_sample_are_private_to_the_owner(client, auth):
    other = new_session(client)
    client.patch(HALWA, headers=auth, json={"title": "My halwa"})
    client.post(f"{HALWA}/favorite", headers=auth, json={"favorite": True})
    theirs = client.get(HALWA, headers=other).json()["data"]
    assert theirs["title"] == "Gajar Ka Halwa"
    assert theirs["favorite"] is False


def test_another_owner_cannot_read_or_change_a_recipe(client, auth):
    recipe_id, other = draft(client, auth), new_session(client)
    path = f"{API}/recipes/{recipe_id}"
    assert client.get(path, headers=other).status_code == 404
    assert client.patch(path, headers=other, json={"title": "stolen"}).status_code == 404
    assert client.delete(path, headers=other).status_code == 404
    assert client.get(f"{path}/video", headers=other).status_code == 404
    assert client.post(f"{API}/jobs", headers=other, json={"recipe_id": recipe_id}).status_code == 404


def test_another_owner_cannot_claim_an_upload(client, auth):
    upload_id = upload(client, auth)
    r = client.post(f"{API}/recipes", headers=new_session(client), json=recipe_body(upload_id))
    assert r.status_code == 404


def test_another_owner_cannot_see_or_retry_a_job(client, auth):
    job = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": draft(client, auth)}).json()["data"]
    other = new_session(client)
    assert client.get(f"{API}/jobs/{job['id']}", headers=other).status_code == 404
    assert client.post(f"{API}/jobs/{job['id']}/retry", headers=other).status_code == 404
    assert client.get(f"{API}/jobs", headers=other).json()["data"] == []


def test_another_owner_cannot_touch_a_collection(client, auth):
    c = client.post(f"{API}/collections", headers=auth, json={"name": "Diwali"}).json()["data"]
    other = new_session(client)
    assert client.delete(f"{API}/collections/{c['id']}", headers=other).status_code == 404
    assert client.put(f"{API}/collections/{c['id']}/recipes/masala-chai", headers=other).status_code == 404


# --- recipe management


def test_get_unknown_recipe(client, auth):
    r = client.get(f"{API}/recipes/nope", headers=auth)
    assert r.status_code == 404
    assert r.json() == {"success": False, "data": None, "error": {"code": "not_found", "message": "That recipe doesn’t exist."}}


def test_patch_merges_edits(client, auth):
    client.patch(HALWA, headers=auth, json={"title": "  Dadi's halwa  "})
    r = client.patch(HALWA, headers=auth, json={"family_story": "New story"})
    assert r.json()["data"]["title"] == "Dadi's halwa"
    assert r.json()["data"]["family_story"] == "New story"


@pytest.mark.parametrize(
    "body",
    [{}, {"title": ""}, {"title": "   "}, {"title": None}, {"title": "x" * 121}, {"steps": []}, {"is_demo": False}, {"deleted": True}],
)
def test_patch_validation(client, auth, body):
    assert client.patch(HALWA, headers=auth, json=body).status_code == 422


def test_validation_errors_do_not_echo_submitted_content(client, auth):
    r = client.patch(HALWA, headers=auth, json={"family_story": "SECRET" * 600})
    assert r.status_code == 422
    assert "SECRET" not in r.text


def test_soft_delete_and_restore(client, auth):
    assert client.delete(HALWA, headers=auth).status_code == 200
    assert "gajar-ka-halwa" not in [r["id"] for r in client.get(f"{API}/recipes", headers=auth).json()["data"]]
    deleted = client.get(f"{API}/recipes?deleted=true", headers=auth).json()["data"]
    assert [r["id"] for r in deleted] == ["gajar-ka-halwa"]
    r = client.patch(HALWA, headers=auth, json={"deleted": False})
    assert r.json()["data"]["deleted_at"] is None


def test_deleted_recipe_cannot_be_modified_until_restored(client, auth):
    client.delete(HALWA, headers=auth)
    assert client.patch(HALWA, headers=auth, json={"title": "x"}).json()["error"]["code"] == "recipe_deleted"
    assert client.post(f"{HALWA}/favorite", headers=auth, json={"favorite": True}).status_code == 409


def test_permanent_delete_requires_soft_delete_first(client, auth):
    r = client.delete(f"{HALWA}?permanent=true", headers=auth)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "not_deleted"


def test_permanent_delete_removes_recipe_jobs_and_video(client, auth, settings):
    recipe_id = draft(client, auth)
    job = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": recipe_id}).json()["data"]
    wait_for(client, auth, job["id"])
    assert len(media_files(settings)) == 1
    path = f"{API}/recipes/{recipe_id}"
    client.delete(path, headers=auth)
    assert client.delete(f"{path}?permanent=true", headers=auth).status_code == 200
    assert client.get(path, headers=auth).status_code == 404
    assert client.get(f"{API}/jobs/{job['id']}", headers=auth).status_code == 404
    assert media_files(settings) == []


def test_favorite_is_idempotent(client, auth):
    for _ in range(2):
        r = client.post(f"{HALWA}/favorite", headers=auth, json={"favorite": True})
        assert r.json()["data"]["favorite"] is True
    r = client.post(f"{HALWA}/favorite", headers=auth, json={"favorite": False})
    assert r.json()["data"]["favorite"] is False


def test_checklist(client, auth):
    path = f"{HALWA}/checklist"
    client.post(path, headers=auth, json={"ingredient": "Ghee", "checked": True})
    r = client.post(path, headers=auth, json={"ingredient": "Sugar", "checked": True})
    assert r.json()["data"]["checked"] == ["Ghee", "Sugar"]
    r = client.post(path, headers=auth, json={"ingredient": "Ghee", "checked": False})
    assert r.json()["data"]["checked"] == ["Sugar"]
    r = client.post(path, headers=auth, json={"clear": True})
    assert r.json()["data"]["checked"] == []


def test_checklist_rejects_unknown_ingredient(client, auth):
    r = client.post(f"{HALWA}/checklist", headers=auth, json={"ingredient": "Uranium", "checked": True})
    assert r.status_code == 422


@pytest.mark.parametrize("body", [{}, {"ingredient": "Ghee"}, {"clear": True, "ingredient": "Ghee", "checked": True}])
def test_checklist_validation(client, auth, body):
    assert client.post(f"{HALWA}/checklist", headers=auth, json=body).status_code == 422


# --- measurement confirmation (user corrections)


def decide(client, auth, **body):
    return client.post(f"{HALWA}/confirm-measurement", headers=auth, json=body)


def test_confirm_uses_the_stored_estimate(client, auth):
    r = decide(client, auth, interpretation_id="ghee", status="confirmed")
    assert r.json()["data"]["decisions"] == {"ghee": {"status": "confirmed", "value": "One heaped scoop from a small steel spoon"}}


def test_client_cannot_choose_the_value_of_a_confirmation(client, auth):
    assert decide(client, auth, interpretation_id="ghee", status="confirmed", value="5 kg").status_code == 422


def test_cannot_confirm_when_there_is_no_estimate(client, auth):
    r = decide(client, auth, interpretation_id="milk", status="confirmed")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "no_estimate"


def test_correction_preserves_the_original_interpretation(client, auth):
    data = decide(client, auth, interpretation_id="ghee", status="corrected", value="2 tablespoons").json()["data"]
    assert data["decisions"]["ghee"] == {"status": "corrected", "value": "2 tablespoons"}
    ghee = next(i for i in data["interpretations"] if i["id"] == "ghee")
    assert ghee["estimated_quantity"] == "One heaped scoop from a small steel spoon"
    assert ghee["original_instruction"] == "Thoda sa ghee daal do"


@pytest.mark.parametrize("body", [{"status": "corrected"}, {"status": "corrected", "value": "  "}, {"status": "unknown", "value": "1 cup"}, {"status": "maybe"}])
def test_decision_validation(client, auth, body):
    assert decide(client, auth, interpretation_id="ghee", **body).status_code == 422


def test_unknown_then_clear(client, auth):
    r = decide(client, auth, interpretation_id="milk", status="unknown")
    assert r.json()["data"]["decisions"]["milk"] == {"status": "unknown", "value": None}
    r = decide(client, auth, interpretation_id="milk", status=None)
    assert r.json()["data"]["decisions"] == {}


def test_decision_for_unknown_interpretation(client, auth):
    assert decide(client, auth, interpretation_id="nope", status="unknown").status_code == 404


# --- chat and compare


def ask(client, auth, question: str) -> dict:
    r = client.post(f"{HALWA}/chat", headers=auth, json={"question": question})
    assert r.status_code == 200
    return r.json()["data"]


def test_chat_does_not_invent_a_quantity(client, auth):
    assert "doesn’t establish a quantity" in ask(client, auth, "how much doodh?")["text"]


def test_chat_labels_an_estimate(client, auth):
    assert "an estimate, not yet confirmed" in ask(client, auth, "How much ghee should I add?")["text"]


def test_chat_prefers_the_family_answer(client, auth):
    decide(client, auth, interpretation_id="ghee", status="corrected", value="2 tablespoons")
    assert "your family recorded “2 tablespoons”" in ask(client, auth, "How much ghee?")["text"]


@pytest.mark.parametrize("question", ["cardamom", "elaichi", "इलायची"])
def test_chat_cites_steps_in_english_hinglish_and_hindi(client, auth, question):
    assert 6 in ask(client, auth, question)["step_orders"]


def test_chat_admits_when_it_does_not_know(client, auth):
    answer = ask(client, auth, "Can I use a microwave?")
    assert answer["step_orders"] == []
    assert answer["engine"] == "local-search"


def test_chat_about_a_draft(client, auth):
    r = client.post(f"{API}/recipes/{draft(client, auth)}/chat", headers=auth, json={"question": "hello"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "recipe_not_ready"


def test_compare_is_honestly_unavailable(client, auth):
    r = client.post(f"{HALWA}/compare?step=1", headers=auth)
    assert r.status_code == 501
    assert r.json()["error"]["code"] == "ai_unavailable"


# --- collections


def test_collection_lifecycle(client, auth):
    c = client.post(f"{API}/collections", headers=auth, json={"name": "Winter"}).json()["data"]
    path = f"{API}/collections/{c['id']}/recipes/masala-chai"
    assert client.put(path, headers=auth).json()["data"]["recipe_ids"] == ["masala-chai"]
    assert client.put(path, headers=auth).json()["data"]["recipe_ids"] == ["masala-chai"]
    client.delete(f"{API}/recipes/masala-chai", headers=auth)
    assert client.get(f"{API}/collections", headers=auth).json()["data"][0]["recipe_ids"] == []
    client.patch(f"{API}/recipes/masala-chai", headers=auth, json={"deleted": False})
    assert client.delete(path, headers=auth).json()["data"]["recipe_ids"] == []
    assert client.delete(f"{API}/collections/{c['id']}", headers=auth).status_code == 200
    assert client.get(f"{API}/collections", headers=auth).json()["data"] == []


def test_collection_name_is_required(client, auth):
    assert client.post(f"{API}/collections", headers=auth, json={"name": "  "}).status_code == 422


# --- uploads


@pytest.mark.parametrize(("name", "content_type"), [("notes.txt", "text/plain"), ("evil.exe", "video/mp4"), ("a.webm", "video/mp4")])
def test_presign_rejects_wrong_types(client, auth, name, content_type):
    r = presign(client, auth, name=name, content_type=content_type)
    assert r.status_code == 415


def test_presign_rejects_oversized_files(client, auth):
    r = client.post(f"{API}/uploads/presign", headers=auth, json={"filename": "a.mp4", "content_type": "video/mp4", "size": 2 * 1024 * 1024})
    assert r.status_code == 413


@pytest.mark.parametrize(("data", "name", "content_type"), [(WEBM, "a.webm", "video/webm"), (MP4, "a.mp4", "video/mp4"), (MP4, "a.MOV", "video/quicktime")])
def test_accepts_each_supported_container(client, auth, data, name, content_type):
    assert upload(client, auth, data, name, content_type)


def test_rejects_a_renamed_non_video(client, auth, settings):
    fake = b"this is definitely not a video" * 10
    target = presign(client, auth, fake).json()["data"]
    r = client.put(target["url"], content=fake)
    assert r.status_code == 415
    assert media_files(settings) == []


def test_rejects_more_bytes_than_declared(client, auth, settings):
    target = presign(client, auth).json()["data"]
    assert client.put(target["url"], content=WEBM + b"extra").status_code == 413
    assert media_files(settings) == []


def test_rejects_a_truncated_upload_and_allows_retry(client, auth, settings):
    target = presign(client, auth).json()["data"]
    r = client.put(target["url"], content=WEBM[:-10])
    assert r.json()["error"]["code"] == "incomplete_upload"
    assert media_files(settings) == []
    assert client.put(target["url"], content=WEBM).status_code == 200


def test_upload_url_is_single_use(client, auth):
    target = presign(client, auth).json()["data"]
    assert client.put(target["url"], content=WEBM).status_code == 200
    r = client.put(target["url"], content=WEBM)
    assert r.json()["error"]["code"] == "already_uploaded"


def with_query(url: str, **changes) -> str:
    parts = urlparse(url)
    query = {k: v[0] for k, v in parse_qs(parts.query).items()} | changes
    return parts._replace(query=urlencode(query)).geturl()


@pytest.mark.parametrize("changes", [{"signature": "0" * 64}, {"expires": "9999999999"}])
def test_tampered_upload_urls_are_rejected(client, auth, changes):
    target = presign(client, auth).json()["data"]
    assert client.put(with_query(target["url"], **changes), content=WEBM).status_code == 403


def test_expired_upload_url_is_rejected(client, auth, monkeypatch):
    target = presign(client, auth).json()["data"]
    later = time.time() + 3600
    monkeypatch.setattr("app.services.storage.time.time", lambda: later)
    assert client.put(target["url"], content=WEBM).status_code == 403


def test_abandoned_uploads_are_cleaned_up(client, auth, settings):
    upload(client, auth)
    kept = draft(client, auth)
    assert len(media_files(settings)) == 2
    from app.repositories.sqlite import Database
    with Database(settings.data_dir / "virasat.db").tx(write=True) as c:
        c.execute("UPDATE uploads SET created_at = '2000-01-01T00:00:00+00:00'")
    client.app.state.container.remove_abandoned_uploads()
    assert len(media_files(settings)) == 1
    assert client.get(f"{API}/recipes/{kept}", headers=auth).status_code == 200


# --- recipes from uploads, and playback


def test_create_recipe_from_upload(client, auth):
    r = client.post(f"{API}/recipes", headers=auth, json=recipe_body(upload(client, auth)))
    assert r.status_code == 201
    data = r.json()["data"]
    assert data["status"] == "draft"
    assert data["is_demo"] is False
    assert data["has_video"] is True
    assert data["cook"] == {"name": "Shanta", "relation": "Nani"}
    assert data["ingredients"] == data["steps"] == data["interpretations"] == []


def test_create_recipe_is_idempotent_per_upload(client, auth):
    body = recipe_body(upload(client, auth))
    first = client.post(f"{API}/recipes", headers=auth, json=body)
    again = client.post(f"{API}/recipes", headers=auth, json=body)
    assert again.status_code == 200
    assert again.json()["data"]["id"] == first.json()["data"]["id"]
    assert len(client.get(f"{API}/recipes", headers=auth).json()["data"]) == 7


def test_create_recipe_before_bytes_arrive(client, auth):
    upload_id = presign(client, auth).json()["data"]["upload_id"]
    r = client.post(f"{API}/recipes", headers=auth, json=recipe_body(upload_id))
    assert r.json()["error"]["code"] == "upload_incomplete"


@pytest.mark.parametrize("changes", [{"consent": False}, {"title": ""}, {"cook_name": "  "}, {"language": "Klingon"}, {"cuisine": ""}])
def test_create_recipe_validation(client, auth, changes):
    r = client.post(f"{API}/recipes", headers=auth, json=recipe_body(upload(client, auth), **changes))
    assert r.status_code == 422


def test_playback_supports_range_requests(client, auth):
    url = client.get(f"{API}/recipes/{draft(client, auth)}/video", headers=auth).json()["data"]["url"]
    full = client.get(url)
    assert full.status_code == 200 and full.content == WEBM
    part = client.get(url, headers={"Range": "bytes=4-22"})
    assert part.status_code == 206 and part.content == WEBM[4:23]


def test_playback_requires_a_valid_signature(client, auth):
    url = client.get(f"{API}/recipes/{draft(client, auth)}/video", headers=auth).json()["data"]["url"]
    assert client.get(with_query(url, signature="0" * 64)).status_code == 403


def test_upload_signature_cannot_be_used_to_download(client, auth):
    target = presign(client, auth).json()["data"]
    client.put(target["url"], content=WEBM)
    assert client.get(target["url"]).status_code == 403


def test_sample_recipes_have_no_video(client, auth):
    assert client.get(f"{HALWA}/video", headers=auth).status_code == 404
