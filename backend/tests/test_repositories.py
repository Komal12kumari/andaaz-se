"""One contract for both databases. Every test here runs against SQLite and against DynamoDB (served by moto)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import boto3
import pytest
from moto import mock_aws

from app.models.api import DecisionOut, JobError, JobStatus, RecipeOut, RecipePatch, StageOut, StageStatus
from app.models.recipe import Cook, Recipe
from app.repositories import dynamodb, sqlite
from app.repositories.base import Upload
from tests.test_recipe_models import SAMPLES

ALICE, BOB = "a" * 32, "b" * 32
HALWA = "gajar-ka-halwa"
STAGES = [StageOut(key="upload", status=StageStatus.PENDING), StageOut(key="prepare", status=StageStatus.PENDING)]


def create_table(session, name="virasat-test"):
    session.client("dynamodb").create_table(
        TableName=name, BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": k, "AttributeType": "S"} for k in ("pk", "sk")],
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}, {"AttributeName": "sk", "KeyType": "RANGE"}],
    )


@pytest.fixture(params=["sqlite", "dynamodb"])
def db(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        database = sqlite.Database(tmp_path / "test.db")
        yield SimpleNamespace(
            recipes=sqlite.SqliteRecipes(database), uploads=sqlite.SqliteUploads(database),
            jobs=sqlite.SqliteJobs(database), collections=sqlite.SqliteCollections(database), usage=sqlite.SqliteUsage(database),
        )
        return
    for key in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    with mock_aws():
        session = boto3.Session(region_name="ap-south-1")
        create_table(session)
        table = dynamodb.Table(session, "virasat-test")
        yield SimpleNamespace(
            recipes=dynamodb.DynamoRecipes(table), uploads=dynamodb.DynamoUploads(table),
            jobs=dynamodb.DynamoJobs(table), collections=dynamodb.DynamoCollections(table), usage=dynamodb.DynamoUsage(table),
        )


@pytest.fixture
def owned(db):
    samples = [Recipe.model_validate(r) for r in SAMPLES]
    db.recipes.create_owner(ALICE, samples)
    db.recipes.create_owner(BOB, samples)
    return db


def new_upload(db, owner=ALICE, age=timedelta()) -> str:
    upload_id = uuid.uuid4().hex
    db.uploads.create(Upload(upload_id, owner, "dadi.mp4", "video/mp4", 10, None, datetime.now(UTC) - age))
    return upload_id


def new_draft(db, upload_id: str, owner=ALICE) -> str:
    draft = RecipeOut(
        id=uuid.uuid4().hex, status="draft", title="Kheer", is_demo=False, cook=Cook(name="Shanta", relation="Nani"),
        cuisine="", language="", art="draft", summary="", ingredients=[], steps=[], interpretations=[],
        favorite=False, decisions={}, checked=[], has_video=True, created_at=datetime.now(UTC), deleted_at=None,
    )
    return db.recipes.create_draft(owner, draft, upload_id)


# --- recipes


def test_a_new_owner_gets_the_samples_in_order(owned):
    assert [r.id for r in owned.recipes.list(ALICE, deleted=False)] == [r["id"] for r in SAMPLES]


def test_everything_is_scoped_to_its_owner(owned):
    recipe_id = new_draft(owned, new_upload(owned))
    assert owned.recipes.get(BOB, recipe_id) is None
    assert owned.recipes.upload_id_for(BOB, recipe_id) is None
    owned.recipes.set_favorite(ALICE, HALWA, True)
    assert not owned.recipes.get(BOB, HALWA).favorite


def test_edits_accumulate_over_the_original(owned):
    owned.recipes.patch(ALICE, HALWA, RecipePatch(title="Dadi’s halwa"))
    owned.recipes.patch(ALICE, HALWA, RecipePatch(summary="Winters."))
    recipe = owned.recipes.get(ALICE, HALWA)
    assert (recipe.title, recipe.summary) == ("Dadi’s halwa", "Winters.")


def test_soft_delete_and_restore(owned):
    owned.recipes.soft_delete(ALICE, HALWA)
    assert [r.id for r in owned.recipes.list(ALICE, deleted=True)] == [HALWA]
    owned.recipes.patch(ALICE, HALWA, RecipePatch(deleted=False))
    assert owned.recipes.get(ALICE, HALWA).deleted_at is None


def test_decisions(owned):
    owned.recipes.set_decision(ALICE, HALWA, "ghee", DecisionOut(status="corrected", value="2 spoons"))
    owned.recipes.set_decision(ALICE, HALWA, "milk", DecisionOut(status="unknown"))
    owned.recipes.set_decision(ALICE, HALWA, "milk", None)
    assert owned.recipes.get(ALICE, HALWA).decisions == {"ghee": DecisionOut(status="corrected", value="2 spoons")}


def test_checklist_keeps_the_order_things_were_ticked(owned):
    for name in ("Sugar", "Ghee", "Almonds"):
        owned.recipes.set_checked(ALICE, HALWA, name, True)
    owned.recipes.set_checked(ALICE, HALWA, "Ghee", False)
    assert owned.recipes.get(ALICE, HALWA).checked == ["Sugar", "Almonds"]
    owned.recipes.clear_checked(ALICE, HALWA)
    assert owned.recipes.get(ALICE, HALWA).checked == []


def test_cooking_step(owned):
    owned.recipes.set_cooking_step(ALICE, HALWA, 4)
    assert owned.recipes.get(ALICE, HALWA).cooking_step == 4
    owned.recipes.set_cooking_step(ALICE, HALWA, None)
    assert owned.recipes.get(ALICE, HALWA).cooking_step is None


def test_writes_to_a_purged_recipe_do_not_bring_it_back(owned):
    owned.recipes.purge(ALICE, HALWA)
    owned.recipes.set_favorite(ALICE, HALWA, True)
    owned.recipes.set_cooking_step(ALICE, HALWA, 2)
    owned.recipes.soft_delete(ALICE, HALWA)
    assert owned.recipes.get(ALICE, HALWA) is None


def test_one_upload_makes_one_recipe(owned):
    upload_id = new_upload(owned)
    first = new_draft(owned, upload_id)
    assert new_draft(owned, upload_id) == first
    assert owned.recipes.find_by_upload(ALICE, upload_id) == first
    assert owned.recipes.find_by_upload(BOB, upload_id) is None


def test_uploaded_recipes_come_before_the_samples_newest_first(owned):
    older = new_draft(owned, new_upload(owned))
    newer = new_draft(owned, new_upload(owned))
    assert [r.id for r in owned.recipes.list(ALICE, deleted=False)][:3] == [newer, older, HALWA]


def test_a_generated_recipe_replaces_a_draft_once(owned):
    recipe_id = new_draft(owned, new_upload(owned))
    generated = Recipe.model_validate({**SAMPLES[0], "id": recipe_id, "summary": "first"})
    owned.recipes.save_generated(ALICE, generated)
    owned.recipes.save_generated(ALICE, generated.model_copy(update={"summary": "second"}))
    assert (owned.recipes.get(ALICE, recipe_id).status, owned.recipes.get(ALICE, recipe_id).summary) == ("ready", "first")


def test_create_owner_twice_is_harmless(owned):
    owned.recipes.set_favorite(ALICE, HALWA, True)
    assert owned.recipes.owner_exists(ALICE)


# --- sessions


def test_ending_sessions_moves_the_epoch(owned):
    assert owned.recipes.session_epoch(ALICE) == 0
    owned.recipes.end_sessions(ALICE)
    assert owned.recipes.session_epoch(ALICE) == 1
    assert owned.recipes.session_epoch(BOB) == 0
    assert owned.recipes.session_epoch("c" * 32) is None


# --- uploads


def test_an_upload_is_marked_stored_once(owned):
    upload_id = new_upload(owned)
    assert owned.uploads.mark_stored(upload_id, "abc")
    assert not owned.uploads.mark_stored(upload_id, "def")
    assert owned.uploads.get(upload_id).sha256 == "abc"


def test_only_old_unattached_uploads_are_abandoned(owned):
    old = new_upload(owned, age=timedelta(days=2))
    attached = new_upload(owned, age=timedelta(days=2))
    new_draft(owned, attached)
    new_upload(owned)
    assert owned.uploads.unattached_before(datetime.now(UTC) - timedelta(days=1)) == [old]


def test_deleting_an_upload(owned):
    upload_id = new_upload(owned, age=timedelta(days=2))
    owned.uploads.delete(upload_id)
    assert owned.uploads.get(upload_id) is None
    assert owned.uploads.unattached_before(datetime.now(UTC)) == []


# --- collections


def test_collections_hide_deleted_and_purged_recipes(owned):
    collection = owned.collections.create(ALICE, "Diwali")
    owned.collections.set_member(ALICE, collection.id, HALWA, True)
    owned.collections.set_member(ALICE, collection.id, "masala-chai", True)
    owned.recipes.soft_delete(ALICE, HALWA)
    assert owned.collections.get(ALICE, collection.id).recipe_ids == ["masala-chai"]
    owned.recipes.purge(ALICE, "masala-chai")
    assert owned.collections.list(ALICE)[0].recipe_ids == []


def test_collections_are_private(owned):
    collection = owned.collections.create(ALICE, "Diwali")
    assert owned.collections.get(BOB, collection.id) is None
    owned.collections.delete(BOB, collection.id)
    assert owned.collections.get(ALICE, collection.id) is not None


# --- jobs


def job_for(db, owner=ALICE):
    recipe_id = new_draft(db, new_upload(db, owner), owner)
    job, created = db.jobs.create_or_get_active(owner, recipe_id, STAGES, allow_cloud=True)
    assert created
    return job


def test_a_recipe_has_one_active_job(owned):
    job = job_for(owned)
    again, created = owned.jobs.create_or_get_active(ALICE, job.recipe_id, STAGES, allow_cloud=True)
    assert (again.id, created) == (job.id, False)


def test_simultaneous_requests_create_one_job(owned):
    recipe_id = new_draft(owned, new_upload(owned))
    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(lambda _: owned.jobs.create_or_get_active(ALICE, recipe_id, STAGES, allow_cloud=False), range(12)))
    assert len({job.id for job, _ in results}) == 1
    assert sum(created for _, created in results) == 1


def test_a_queued_job_is_claimed_once(owned):
    job = job_for(owned)
    claimed = owned.jobs.claim_next()
    assert (claimed.id, claimed.owner_id, claimed.allow_cloud) == (job.id, ALICE, True)
    assert owned.jobs.claim_next() is None
    assert owned.jobs.get(ALICE, job.id).status is JobStatus.RUNNING


def test_jobs_are_claimed_oldest_first(owned):
    first, second = job_for(owned), job_for(owned)
    assert [owned.jobs.claim_next().id, owned.jobs.claim_next().id] == [first.id, second.id]


def test_a_failed_job_can_be_retried_and_keeps_finished_stages(owned):
    job = job_for(owned)
    owned.jobs.claim_next()
    stages = [StageOut(key="upload", status=StageStatus.DONE), StageOut(key="prepare", status=StageStatus.FAILED)]
    owned.jobs.save_progress(job.id, JobStatus.FAILED, stages, JobError(code="boom", message="It broke."))
    assert owned.jobs.get(ALICE, job.id).error.code == "boom"

    assert owned.jobs.requeue(ALICE, job.id, allow_cloud=False)
    retried = owned.jobs.get(ALICE, job.id)
    assert (retried.status, retried.attempt, retried.error) == (JobStatus.QUEUED, 2, None)
    assert [s.status for s in retried.stages] == [StageStatus.DONE, StageStatus.PENDING]
    claimed = owned.jobs.claim_next()
    assert (claimed.id, claimed.allow_cloud) == (job.id, False)


def test_an_active_job_cannot_be_retried(owned):
    job = job_for(owned)
    assert not owned.jobs.requeue(ALICE, job.id, allow_cloud=True)


def test_an_old_job_cannot_be_retried_while_a_newer_one_is_active(owned):
    job = job_for(owned)
    owned.jobs.claim_next()
    owned.jobs.save_progress(job.id, JobStatus.FAILED, STAGES, None)
    newer, created = owned.jobs.create_or_get_active(ALICE, job.recipe_id, STAGES, allow_cloud=True)
    assert created and newer.id != job.id
    assert not owned.jobs.requeue(ALICE, job.id, allow_cloud=True)


def test_someone_else_cannot_see_or_retry_a_job(owned):
    job = job_for(owned)
    owned.jobs.claim_next()
    owned.jobs.save_progress(job.id, JobStatus.FAILED, STAGES, None)
    assert owned.jobs.get(BOB, job.id) is None
    assert owned.jobs.list(BOB) == []
    assert not owned.jobs.requeue(BOB, job.id, allow_cloud=True)


def test_interrupted_jobs_are_queued_again_on_restart(owned):
    job = job_for(owned)
    owned.jobs.claim_next()
    assert owned.jobs.recover_interrupted() == 1
    assert owned.jobs.claim_next().id == job.id


def test_finished_jobs_are_not_recovered(owned):
    job = job_for(owned)
    owned.jobs.claim_next()
    owned.jobs.save_progress(job.id, JobStatus.SUCCEEDED, STAGES, None)
    assert owned.jobs.recover_interrupted() == 0


def test_job_titles_follow_family_edits_and_deleted_recipes_drop_out(owned):
    job = job_for(owned)
    owned.recipes.patch(ALICE, job.recipe_id, RecipePatch(title="Nani’s kheer"))
    assert [j.recipe_title for j in owned.jobs.list(ALICE)] == ["Nani’s kheer"]
    owned.recipes.soft_delete(ALICE, job.recipe_id)
    assert owned.jobs.list(ALICE) == []


def test_purging_a_recipe_removes_its_jobs(owned):
    job = job_for(owned)
    owned.recipes.purge(ALICE, job.recipe_id)
    assert owned.jobs.get(ALICE, job.id) is None
    assert owned.jobs.claim_next() is None


# --- usage


def test_usage_stops_at_the_limit_per_key_and_day(db):
    assert [db.usage.consume("videos:alice", "2026-12-17", 2) for _ in range(3)] == [True, True, False]
    assert db.usage.consume("videos:bob", "2026-12-17", 2)
    assert db.usage.consume("videos:alice", "2026-12-18", 2)


def test_a_zero_limit_allows_nothing(db):
    assert not db.usage.consume("photos:alice", "2026-12-17", 0)


# --- recovery and deletion


def test_a_job_that_keeps_being_interrupted_is_failed(owned):
    job = job_for(owned)
    for _ in range(3):
        assert owned.jobs.claim_next().id == job.id
        assert owned.jobs.recover_interrupted() == 1
    owned.jobs.claim_next()
    assert owned.jobs.recover_interrupted() == 0
    stopped = owned.jobs.get(ALICE, job.id)
    assert (stopped.status, stopped.error.code) == (JobStatus.FAILED, "interrupted_repeatedly")
    assert not owned.jobs.is_active(ALICE, job.recipe_id)

    assert owned.jobs.requeue(ALICE, job.id, allow_cloud=True)
    owned.jobs.claim_next()
    assert owned.jobs.recover_interrupted() == 1


def test_a_recipe_is_active_while_its_job_is_queued_or_running(owned):
    job = job_for(owned)
    assert owned.jobs.is_active(ALICE, job.recipe_id)
    assert not owned.jobs.is_active(BOB, job.recipe_id)
    owned.jobs.claim_next()
    assert owned.jobs.is_active(ALICE, job.recipe_id)
    owned.jobs.save_progress(job.id, JobStatus.SUCCEEDED, STAGES, None)
    assert not owned.jobs.is_active(ALICE, job.recipe_id)


def test_a_released_upload_is_collected_by_the_sweep(owned):
    upload_id = new_upload(owned, age=timedelta(days=2))
    recipe_id = new_draft(owned, upload_id)
    owned.recipes.purge(ALICE, recipe_id)
    owned.uploads.release(upload_id)
    assert owned.uploads.unattached_before(datetime.now(UTC) - timedelta(days=1)) == [upload_id]
