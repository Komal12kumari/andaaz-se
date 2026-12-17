"""The app on DynamoDB and S3, both served in-process by moto. Real boto3, real presigned URLs, real FFmpeg."""

import time
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import boto3
import pytest
import requests
from fastapi.testclient import TestClient
from moto import mock_aws

from app.core.config import Settings
from app.main import create_app
from app.services.artifacts import Artifacts
from app.services.container import ConfigurationError, build_container
from app.services.s3 import S3Mirror
from tests.media_factory import colours
from tests.test_repositories import create_table

API = "/api/v1"
BUCKET, TABLE, REGION = "virasat-test-media", "virasat-test", "ap-south-1"


@pytest.fixture
def cloud(monkeypatch):
    for key in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        session = boto3.Session(region_name=REGION)
        create_table(session, TABLE)
        s3 = session.client("s3")
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})

        def keys() -> set[str]:
            return {o["Key"] for o in s3.list_objects_v2(Bucket=BUCKET).get("Contents", [])}

        yield SimpleNamespace(s3=s3, keys=keys)


def settings_for(tmp_path, **overrides) -> Settings:
    values = dict(
        data_dir=tmp_path / "data", database_backend="dynamodb", storage_backend="s3",
        aws_region=REGION, s3_media_bucket=BUCKET, dynamodb_table=TABLE,
    )
    return Settings(_env_file=None, **(values | overrides))


@pytest.fixture
def client(cloud, tmp_path):
    with TestClient(create_app(settings_for(tmp_path))) as c:
        yield c


@pytest.fixture
def auth(client):
    token = client.post(f"{API}/session").json()["data"]["token"]
    return {"Authorization": f"Bearer {token}"}


def presign(client, auth, data: bytes) -> dict:
    r = client.post(f"{API}/uploads/presign", headers=auth, json={
        "filename": "dadi.mp4", "content_type": "video/mp4", "size": len(data),
    })
    assert r.status_code == 201, r.text
    return r.json()["data"]


def create(client, auth, upload_id: str):
    return client.post(f"{API}/recipes", headers=auth, json={
        "upload_id": upload_id, "title": "Kheer", "cook_name": "Kamla", "cook_relation": "Nani",
        "language": "Hinglish", "cuisine": "North Indian", "consent": True,
    })


def put(target: dict, data: bytes):
    return requests.put(target["url"], data=data, headers=target["headers"], timeout=10)


@pytest.fixture
def video(tmp_path):
    return colours(tmp_path / "cooking.mp4", [("red", 3), ("blue", 3)]).read_bytes()


def test_the_browser_is_sent_to_the_bucket_with_a_short_lived_url(client, auth):
    target = presign(client, auth, b"x" * 100)
    assert BUCKET in target["url"]
    assert "X-Amz-Expires=" in target["url"]
    signed = target["url"].split("X-Amz-SignedHeaders=")[1].split("&")[0]
    for header in ("content-length", "content-type", "if-none-match"):
        assert header in signed


def test_the_url_names_the_region_so_a_new_bucket_does_not_redirect(client, auth):
    target = presign(client, auth, b"x" * 100)
    assert target["url"].startswith(f"https://{BUCKET}.s3.{REGION}.amazonaws.com/uploads/")


def test_uploads_to_the_bucket_are_capped_per_day(cloud, tmp_path):
    with TestClient(create_app(settings_for(tmp_path, ai_daily_uploads=1))) as c:
        headers = {"Authorization": f"Bearer {c.post(f'{API}/session').json()['data']['token']}"}
        presign(c, headers, b"x" * 100)
        r = c.post(f"{API}/uploads/presign", headers=headers, json={"filename": "a.mp4", "content_type": "video/mp4", "size": 100})
        assert (r.status_code, r.json()["error"]["code"]) == (429, "daily_limit")


def test_a_video_put_back_with_the_old_link_is_collected_later(client, auth, cloud, video):
    target = presign(client, auth, video)
    put(target, video)
    recipe_id = create(client, auth, target["upload_id"]).json()["data"]["id"]
    process(client, auth, recipe_id)
    client.delete(f"{API}/recipes/{recipe_id}", headers=auth)
    assert client.delete(f"{API}/recipes/{recipe_id}", headers=auth, params={"permanent": True}).status_code == 200

    assert put(target, video).status_code == 200  # the link is still valid for a few minutes
    services = client.app.state.container
    assert target["upload_id"] in services.uploads.unattached_before(datetime.now(UTC) + timedelta(seconds=1))


def test_a_recipe_cannot_be_deleted_forever_while_its_video_is_processing(client, auth, cloud, video, monkeypatch):
    target = presign(client, auth, video)
    put(target, video)
    recipe_id = create(client, auth, target["upload_id"]).json()["data"]["id"]
    services = client.app.state.container
    monkeypatch.setattr(services.jobs, "is_active", lambda owner, recipe: True)
    client.delete(f"{API}/recipes/{recipe_id}", headers=auth)
    r = client.delete(f"{API}/recipes/{recipe_id}", headers=auth, params={"permanent": True})
    assert (r.status_code, r.json()["error"]["code"]) == (409, "job_active")
    assert f"uploads/{target['upload_id']}" in cloud.keys()


def test_no_recipe_until_the_video_has_arrived(client, auth):
    target = presign(client, auth, b"x" * 100)
    r = create(client, auth, target["upload_id"])
    assert (r.status_code, r.json()["error"]["code"]) == (409, "upload_incomplete")


def test_something_that_is_not_a_video_is_refused_and_deleted(client, auth, cloud):
    data = b"#!/bin/sh\necho not a video\n" * 10
    target = presign(client, auth, data)
    assert put(target, data).status_code == 200
    r = create(client, auth, target["upload_id"])
    assert r.status_code == 415
    assert cloud.keys() == set()


def test_a_file_of_the_wrong_size_is_refused_and_deleted(client, auth, cloud, video):
    target = presign(client, auth, video)
    cloud.s3.put_object(Bucket=BUCKET, Key=f"uploads/{target['upload_id']}", Body=video[:-10])
    r = create(client, auth, target["upload_id"])
    assert (r.status_code, r.json()["error"]["code"]) == (422, "incomplete_upload")
    assert cloud.keys() == set()


def test_the_local_media_endpoints_do_not_exist(client):
    assert client.get(f"{API}/media/{'a' * 32}", params={"expires": 9999999999, "signature": "x"}).status_code == 404
    assert client.put(f"{API}/media/{'a' * 32}", params={"expires": 9999999999, "signature": "x"}, content=b"x").status_code == 404


def process(client, auth, recipe_id: str) -> dict:
    r = client.post(f"{API}/jobs", headers=auth, json={"recipe_id": recipe_id})
    assert r.status_code == 201, r.text
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        job = client.get(f"{API}/jobs/{r.json()['data']['id']}", headers=auth).json()["data"]
        if job["status"] not in ("queued", "running"):
            return job
        time.sleep(0.1)
    raise AssertionError("job did not finish")


def test_upload_process_play_and_delete(client, auth, cloud, video):
    target = presign(client, auth, video)
    assert put(target, video).status_code == 200
    created = create(client, auth, target["upload_id"])
    assert created.status_code == 201, created.text
    recipe_id = created.json()["data"]["id"]

    job = process(client, auth, recipe_id)
    stages = {s["key"]: s["status"] for s in job["stages"]}
    assert (stages["upload"], stages["prepare"], stages["scenes"], stages["listen"]) == ("done", "done", "done", "unavailable"), job

    upload_id = target["upload_id"]
    keys = cloud.keys()
    assert f"uploads/{upload_id}" in keys
    assert {f"work/{upload_id}/media.json", f"work/{upload_id}/scenes.json"} <= keys
    assert any(k.startswith(f"work/{upload_id}/frames/") and k.endswith(".jpg") for k in keys)
    # FFmpeg's working files stay on the machine.
    assert not any(k.endswith((".mp4", ".flac", ".download", ".part")) for k in keys)

    playback = client.get(f"{API}/recipes/{recipe_id}/video", headers=auth).json()["data"]["url"]
    assert requests.get(playback, timeout=10).content == video

    frames = client.get(f"{API}/recipes/{recipe_id}/frames", headers=auth).json()["data"]
    assert frames
    assert requests.get(frames[0]["url"], timeout=10).content.startswith(b"\xff\xd8")

    client.delete(f"{API}/recipes/{recipe_id}", headers=auth)
    assert client.delete(f"{API}/recipes/{recipe_id}", headers=auth, params={"permanent": True}).status_code == 200
    assert cloud.keys() == set()


def test_a_video_replaced_after_it_was_checked_is_not_processed(client, auth, cloud, video):
    target = presign(client, auth, video)
    put(target, video)
    recipe_id = create(client, auth, target["upload_id"]).json()["data"]["id"]
    swapped = video[:-4] + b"evil"
    cloud.s3.put_object(Bucket=BUCKET, Key=f"uploads/{target['upload_id']}", Body=swapped)
    job = process(client, auth, recipe_id)
    assert (job["status"], job["error"]["code"]) == ("failed", "video_corrupted")


def test_a_fresh_machine_fetches_results_and_frames_back(cloud, tmp_path):
    upload_id = "c" * 32
    mirror = S3Mirror(cloud.s3, BUCKET)
    first = Artifacts(tmp_path / "one", mirror)
    first.write(upload_id, "note.json", {"a": 1})
    (first.dir(upload_id) / "frames").mkdir()
    (first.dir(upload_id) / "frames" / "s00001.jpg").write_bytes(b"jpeg")
    first.push_frames(upload_id)

    second = Artifacts(tmp_path / "two", mirror)
    assert second.frame(upload_id, "s00001") == b"jpeg"
    from pydantic import TypeAdapter
    assert second.read_json(upload_id, "note.json", TypeAdapter(dict)) == {"a": 1}
    third = Artifacts(tmp_path / "three", mirror)
    third.pull_frames(upload_id)
    assert (tmp_path / "three" / upload_id / "frames" / "s00001.jpg").read_bytes() == b"jpeg"


@pytest.mark.parametrize(("override", "names"), [
    ({"dynamodb_table": None}, "DYNAMODB_TABLE"),
    ({"s3_media_bucket": None}, "S3_MEDIA_BUCKET"),
    ({"aws_region": None}, "AWS_REGION"),
])
def test_missing_settings_are_named(cloud, tmp_path, override, names):
    with pytest.raises(ConfigurationError, match=names):
        build_container(settings_for(tmp_path, **override))
