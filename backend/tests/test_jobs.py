"""Background processing: stage execution, failure, retry, duplicates and restart recovery."""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.core.config import AppMode
from app.main import create_app
from app.models.api import JobStatus, StageStatus
from app.services.container import ConfigurationError, build_container
from app.workflows.pipeline import Stage, StageFailed, initial_stages
from app.workflows.worker import run_job
from tests.test_api import API, auth, client, draft, media_files, settings, wait_for  # noqa: F401


def start(client, auth, recipe_id):  # noqa: F811
    return client.post(f"{API}/jobs", headers=auth, json={"recipe_id": recipe_id})


def test_job_runs_the_local_stages_then_stops_before_the_first_cloud_stage(client, auth):  # noqa: F811
    r = start(client, auth, draft(client, auth))
    assert r.status_code == 201
    job = wait_for(client, auth, r.json()["data"]["id"])
    assert job["status"] == "blocked"
    assert job["error"] is None
    assert [s["status"] for s in job["stages"]] == ["done"] * 3 + ["unavailable"] + ["pending"] * 5


def test_job_fails_when_the_video_is_missing(client, auth, settings):  # noqa: F811
    recipe_id = draft(client, auth)
    for name in media_files(settings):
        (settings.data_dir / "media" / name).unlink()
    job = wait_for(client, auth, start(client, auth, recipe_id).json()["data"]["id"])
    assert job["status"] == "failed"
    assert job["error"]["code"] == "video_missing"


def test_job_fails_when_the_video_is_corrupted_and_retry_recovers(client, auth, settings):  # noqa: F811
    recipe_id = draft(client, auth)
    path = settings.data_dir / "media" / media_files(settings)[0]
    good = path.read_bytes()
    path.write_bytes(good[:-1] + b"?")
    job = wait_for(client, auth, start(client, auth, recipe_id).json()["data"]["id"])
    assert job["error"]["code"] == "video_corrupted"

    path.write_bytes(good)
    r = client.post(f"{API}/jobs/{job['id']}/retry", headers=auth)
    assert r.status_code == 200
    retried = wait_for(client, auth, job["id"])
    assert retried["status"] == "blocked"
    assert retried["attempt"] == 2
    assert retried["error"] is None


def test_job_for_a_recipe_without_video(client, auth):  # noqa: F811
    r = start(client, auth, "gajar-ka-halwa")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "no_video"


def test_job_for_a_deleted_recipe(client, auth):  # noqa: F811
    recipe_id = draft(client, auth)
    client.delete(f"{API}/recipes/{recipe_id}", headers=auth)
    assert start(client, auth, recipe_id).status_code == 404


def test_jobs_are_listed_with_the_current_recipe_title(client, auth):  # noqa: F811
    recipe_id = draft(client, auth)
    start(client, auth, recipe_id)
    client.patch(f"{API}/recipes/{recipe_id}", headers=auth, json={"title": "Renamed kheer"})
    jobs = client.get(f"{API}/jobs", headers=auth).json()["data"]
    assert [j["recipe_title"] for j in jobs] == ["Renamed kheer"]


# The following drive the repository and runner directly, without the background worker,
# so that states such as "still running" are deterministic.


@pytest.fixture
def services(settings):  # noqa: F811
    return build_container(settings)


@pytest.fixture
def queued(settings):  # noqa: F811
    """A draft recipe in a database with no worker running. Yields (services, owner, recipe_id)."""
    with TestClient(create_app(settings)) as c:
        token = c.post(f"{API}/session").json()["data"]["token"]
        recipe_id = draft(c, {"Authorization": f"Bearer {token}"})
    return build_container(settings), token.split(".")[0], recipe_id


def test_only_one_active_job_per_recipe(queued):
    s, owner, recipe_id = queued
    first, created = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False)
    again, created_again = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False)
    assert created and not created_again
    assert first.id == again.id


def test_simultaneous_requests_create_one_job(queued):
    s, owner, recipe_id = queued
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False), range(24)))
    assert len({job.id for job, _ in results}) == 1
    assert sum(created for _, created in results) == 1


def test_a_job_is_claimed_once(queued):
    s, owner, recipe_id = queued
    s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False)
    with ThreadPoolExecutor(8) as pool:
        claims = list(pool.map(lambda _: s.jobs.claim_next(), range(16)))
    assert sum(c is not None for c in claims) == 1


def test_running_job_cannot_be_retried(queued):
    s, owner, recipe_id = queued
    job, _ = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False)
    s.jobs.claim_next()
    assert s.jobs.requeue(owner, job.id, allow_cloud=False) is False


def test_interrupted_job_is_requeued_on_restart(queued):
    s, owner, recipe_id = queued
    job, _ = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(s.pipeline), allow_cloud=False)
    s.jobs.claim_next()
    assert s.jobs.recover_interrupted() == 1
    assert s.jobs.get(owner, job.id).status is JobStatus.QUEUED


def test_retry_resumes_after_the_completed_stages(queued):
    s, owner, recipe_id = queued
    calls: list[str] = []
    fail_once = [True]

    def first(_job, _stop):
        calls.append("first")

    def second(_job, _stop):
        calls.append("second")
        if fail_once.pop() if fail_once else False:
            raise StageFailed("boom", "It broke.")

    pipeline = [Stage("first", first), Stage("second", second)]
    job, _ = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(pipeline), allow_cloud=False)
    run_job(s.jobs.claim_next(), s.jobs, pipeline)
    assert s.jobs.get(owner, job.id).status is JobStatus.FAILED

    assert s.jobs.requeue(owner, job.id, allow_cloud=False)
    run_job(s.jobs.claim_next(), s.jobs, pipeline)
    final = s.jobs.get(owner, job.id)
    assert final.status is JobStatus.SUCCEEDED
    assert calls == ["first", "second", "second"]


def test_unexpected_exception_fails_the_stage_without_leaking_details(queued):
    s, owner, recipe_id = queued

    def explode(_job, _stop):
        raise RuntimeError("C:/Users/someone/dadi-private.mp4")

    pipeline = [Stage("first", explode)]
    job, _ = s.jobs.create_or_get_active(owner, recipe_id, initial_stages(pipeline), allow_cloud=False)
    run_job(s.jobs.claim_next(), s.jobs, pipeline)
    result = s.jobs.get(owner, job.id)
    assert result.status is JobStatus.FAILED
    assert result.stages[0].status is StageStatus.FAILED
    assert result.error.code == "internal_error"
    assert "dadi" not in result.error.message


def test_data_survives_a_restart(settings):  # noqa: F811
    with TestClient(create_app(settings)) as c:
        headers = {"Authorization": "Bearer " + c.post(f"{API}/session").json()["data"]["token"]}
        recipe_id = draft(c, headers)
        c.post(f"{API}/recipes/gajar-ka-halwa/confirm-measurement", headers=headers, json={"interpretation_id": "ghee", "status": "confirmed"})
    with TestClient(create_app(settings)) as c:
        assert c.get(f"{API}/recipes/{recipe_id}", headers=headers).status_code == 200
        halwa = c.get(f"{API}/recipes/gajar-ka-halwa", headers=headers).json()["data"]
        assert halwa["decisions"]["ghee"]["status"] == "confirmed"


# --- configuration


def test_aws_mode_refuses_to_start_without_its_configuration(settings):  # noqa: F811
    settings.app_mode = AppMode.AWS
    with pytest.raises(ConfigurationError, match="will not fall back"):
        build_container(settings)


@pytest.mark.parametrize("field", ["database_backend", "storage_backend", "auth_backend"])
def test_unknown_backend_refuses_to_start(settings, field):  # noqa: F811
    setattr(settings, field, "something-else")
    with pytest.raises(ConfigurationError, match="no implementation"):
        build_container(settings)
