"""Everything switched on at once, the way it is deployed, in the order a person uses it.

The other test files take one service each. This one runs APP_MODE=aws with Cognito, DynamoDB and S3 together,
because that combination is what production runs. DynamoDB and S3 are moto; Transcribe, Bedrock and Cognito
are tests/fake_aws.py; FFmpeg, OpenCV and PySceneDetect are real. Nothing leaves the machine.
"""

import time
from contextlib import contextmanager

import boto3
import cv2
import numpy as np
import pytest
import requests
from fastapi.testclient import TestClient
from moto import mock_aws

from app.core.config import AppMode, Settings
from app.main import create_app
from tests.fake_aws import FakeAws
from tests.media_factory import colours
from tests.test_repositories import create_table

API = "/api/v1"
BUCKET, TABLE, REGION = "virasat-journey-media", "virasat-journey", "ap-south-1"
DADI = {"email": "dadi@example.com", "password": "Gajar-halwa-9"}
NEIGHBOUR = {"email": "neighbour@example.com", "password": "Masala-chai-7"}


@pytest.fixture
def cloud(monkeypatch):
    fake = FakeAws()
    for key in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    for service in ("TRANSCRIBE", "BEDROCK_RUNTIME", "COGNITO_IDENTITY_PROVIDER"):
        monkeypatch.setenv(f"AWS_ENDPOINT_URL_{service}", fake.url)

    with mock_aws():
        session = boto3.Session(region_name=REGION)
        create_table(session, TABLE)
        s3 = session.client("s3")
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})

        class IntoTheBucket(dict):
            # Real Transcribe writes its result into the app's bucket, so the fake must too.
            def __setitem__(self, path, body):
                bucket, _, key = path.partition("/")
                s3.put_object(Bucket=bucket, Key=key, Body=body)

        fake.objects = IntoTheBucket()
        for person in (DADI, NEIGHBOUR):
            fake.users[person["email"]] = {"password": person["password"], "confirmed": True, "sub": person["email"]}
        fake.start()
        try:
            yield session
        finally:
            fake.stop()


@contextmanager
def server(data_dir):
    settings = Settings(
        _env_file=None, app_mode=AppMode.AWS, data_dir=data_dir,
        database_backend="dynamodb", storage_backend="s3", auth_backend="cognito",
        aws_region=REGION, s3_media_bucket=BUCKET, dynamodb_table=TABLE,
        cognito_user_pool_id="ap-south-1_journey", cognito_client_id="journeyclient",
        bedrock_model_id="test.model-v1", transcribe_poll_seconds=0.05,
    )
    with TestClient(create_app(settings)) as client:
        yield client


def call(client, method: str, path: str, who: dict | None, expect: int = 200, **kwargs):
    r = client.request(method, API + path, headers={**(who or {}), **kwargs.pop("headers", {})}, **kwargs)
    assert r.status_code == expect, f"{method} {path} -> {r.status_code}: {r.text}"
    return r.json()["data"]


def sign_in(client, person) -> dict:
    token = call(client, "POST", "/auth/sign-in", None, json=person)["token"]
    return {"Authorization": f"Bearer {token}"}


def bucket_keys(session) -> set[str]:
    found = session.client("s3").list_objects_v2(Bucket=BUCKET).get("Contents", [])
    return {o["Key"] for o in found}


def photo() -> bytes:
    ok, jpeg = cv2.imencode(".jpg", np.full((64, 64, 3), (40, 120, 180), np.uint8))
    assert ok
    return jpeg.tobytes()


def test_a_family_recipe_from_sign_in_to_permanent_deletion(cloud, tmp_path):
    video = colours(tmp_path / "cooking.mp4", [("red", 4), ("blue", 5)]).read_bytes()

    with server(tmp_path / "first-server") as app:
        # 1. Closed to anyone who hasn't signed in.
        call(app, "GET", "/recipes", None, expect=401)
        dadi = sign_in(app, DADI)

        # 2. Upload straight to the bucket, then create the recipe.
        target = call(app, "POST", "/uploads/presign", dadi, expect=201,
                      json={"filename": "cooking.mp4", "content_type": "video/mp4", "size": len(video)})
        assert requests.put(target["url"], data=video, headers=target["headers"], timeout=10).status_code == 200
        recipe = call(app, "POST", "/recipes", dadi, expect=201, json={
            "upload_id": target["upload_id"], "title": "Cheeni wala ghee", "cook_name": "Kamla", "cook_relation": "Nani",
            "language": "Hinglish", "cuisine": "North Indian", "consent": True,
        })
        rid = recipe["id"]
        path = f"/recipes/{rid}"
        assert recipe["status"] == "draft"

        # 3. All nine stages, to a finished recipe.
        job = call(app, "POST", "/jobs", dadi, expect=201, json={"recipe_id": rid})
        deadline = time.monotonic() + 120
        while job["status"] in ("queued", "running"):
            assert time.monotonic() < deadline, job
            time.sleep(0.3)
            job = call(app, "GET", f"/jobs/{job['id']}", dadi)
        assert job["status"] == "succeeded", job
        assert [s["status"] for s in job["stages"]] == ["done"] * 9

        # 4. The recipe is grounded in what was said.
        recipe = call(app, "GET", path, dadi)
        assert recipe["status"] == "ready"
        assert len(recipe["steps"]) == 2
        sugar = next(i for i in recipe["ingredients"] if i["name"] == "Sugar")
        assert sugar["quantity"] is None, "the model's invented 100 grams must not survive"
        moment = recipe["interpretations"][0]

        # 5. Evidence: the video plays and the frames load.
        link = call(app, "GET", f"{path}/video", dadi)["url"]
        assert requests.get(link, timeout=10).content == video
        frames = call(app, "GET", f"{path}/frames", dadi)
        assert frames
        for frame in frames:
            assert requests.get(frame["url"], timeout=10).content.startswith(b"\xff\xd8"), frame["id"]

        # 6. The family makes it theirs.
        call(app, "POST", f"{path}/confirm-measurement", dadi,
             json={"interpretation_id": moment["id"], "status": "corrected", "value": "2 spoons"})
        call(app, "POST", f"{path}/checklist", dadi, json={"ingredient": "Ghee", "checked": True})
        call(app, "POST", f"{path}/favorite", dadi, json={"favorite": True})
        call(app, "PATCH", path, dadi, json={"title": "Nani ka ghee"})
        collection = call(app, "POST", "/collections", dadi, expect=201, json={"name": "Diwali"})

        # 7. Cook it, ask about it, compare a pan.
        call(app, "POST", f"{path}/cooking", dadi, json={"step": 2})
        answer = call(app, "POST", f"{path}/chat", dadi, json={"question": "What goes in first?"})
        assert "ghee" in str(answer).lower() and "40 grams" not in str(answer)
        compared = call(app, "POST", f"{path}/compare?step=1", dadi,
                        content=photo(), headers={"Content-Type": "image/jpeg"})
        assert "safe to eat" not in str(compared)

        # 8. Somebody else with a valid account gets nothing, on every route.
        other = sign_in(app, NEIGHBOUR)
        for method, route, kwargs in [
            ("GET", path, {}), ("GET", f"{path}/video", {}), ("GET", f"{path}/frames", {}),
            ("PATCH", path, {"json": {"title": "mine now"}}), ("DELETE", path, {}),
            ("POST", f"{path}/favorite", {"json": {"favorite": False}}),
            ("POST", f"{path}/chat", {"json": {"question": "?"}}),
            ("POST", f"{path}/cooking", {"json": {"step": 1}}),
            ("GET", f"/jobs/{job['id']}", {}), ("POST", f"/jobs/{job['id']}/retry", {}),
        ]:
            call(app, method, route, other, expect=404, **kwargs)
        assert call(app, "GET", "/collections", other) == []

    # 9. The server is replaced: new process, empty disk. Nothing may be lost.
    with server(tmp_path / "second-server") as app:
        dadi = sign_in(app, DADI)
        recipe = call(app, "GET", path, dadi)
        assert recipe["title"] == "Nani ka ghee"
        assert recipe["favorite"] is True
        assert recipe["checked"] == ["Ghee"]
        assert recipe["cooking_step"] == 2
        assert recipe["decisions"][moment["id"]] == {"status": "corrected", "value": "2 spoons"}
        assert [c["id"] for c in call(app, "GET", "/collections", dadi)] == [collection["id"]]
        assert call(app, "GET", f"{path}/frames", dadi)
        call(app, "POST", f"{path}/compare?step=1", dadi, content=photo(), headers={"Content-Type": "image/jpeg"})

        # 10. Delete, change your mind, then delete for good.
        call(app, "DELETE", path, dadi)
        assert [r["id"] for r in call(app, "GET", "/recipes?deleted=true", dadi)] == [rid]
        call(app, "PATCH", path, dadi, json={"deleted": False})
        call(app, "DELETE", path, dadi)
        call(app, "DELETE", f"{path}?permanent=true", dadi)
        call(app, "GET", path, dadi, expect=404)
        assert bucket_keys(cloud) == set(), "video, frames, transcript and model output must all be gone"

        # 11. Sign out, and the session is dead.
        call(app, "POST", "/auth/sign-out", dadi)
        call(app, "GET", "/recipes", dadi, expect=401)
