"""DynamoDB implementations of the repository interfaces. One table, string keys `pk` and `sk`.

    O#<owner>   OWNER        a person: session epoch
    O#<owner>   R#<recipe>   a recipe, with its edits, decisions and checklist
    O#<owner>   C#<id>       a collection
    O#<owner>   J#<job>      pointer from a person to one of their jobs
    O#<owner>   A#<recipe>   lock held while that recipe has a queued or running job
    J#<job>     JOB          the job itself
    QUEUE       J#<job>      exists while the job is queued
    RUNNING     J#<job>      exists while the job is running
    U#<upload>  UPLOAD       an upload
    UNATTACHED  <time>#<id>  exists until the upload belongs to a recipe
    USAGE#<key> <day>        a daily counter; expires through the `expires` TTL attribute

Anything that must happen exactly once is a conditional write or a transaction.
"""

from __future__ import annotations

import builtins
import json
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.models.api import (
    CollectionOut,
    DecisionOut,
    JobError,
    JobOut,
    JobStatus,
    RecipeOut,
    RecipePatch,
    RecipeStatus,
    StageOut,
    StageStatus,
)
from app.models.recipe import Recipe
from app.repositories.base import INTERRUPTED_REPEATEDLY, MAX_RECOVERIES, ClaimedJob, Upload


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def _owner(owner_id: str) -> str:
    return f"O#{owner_id}"


def _code(exc: ClientError) -> str:
    return exc.response.get("Error", {}).get("Code", "")


def _lost_race(exc: ClientError) -> bool:
    if _code(exc) == "ConditionalCheckFailedException":
        return True
    if _code(exc) != "TransactionCanceledException":
        return False
    reasons = exc.response.get("CancellationReasons")
    # Only a failed condition means "someone got there first". Throttling and the like must surface.
    return not reasons or any(r.get("Code") in ("ConditionalCheckFailed", "TransactionConflict") for r in reasons)


class Table:
    def __init__(self, session: Any, name: str):
        self.name = name
        self.t = session.resource("dynamodb").Table(name)
        self.client = self.t.meta.client

    def get(self, pk: str, sk: str) -> dict | None:
        return self.t.get_item(Key={"pk": pk, "sk": sk}, ConsistentRead=True).get("Item")

    def query(self, pk: str, prefix: str = "") -> Iterator[dict]:
        condition = Key("pk").eq(pk)
        if prefix:
            condition &= Key("sk").begins_with(prefix)
        kwargs: dict[str, Any] = {"KeyConditionExpression": condition, "ConsistentRead": True}
        while True:
            page = self.t.query(**kwargs)
            yield from page["Items"]
            if "LastEvaluatedKey" not in page:
                return
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def delete(self, pk: str, sk: str) -> None:
        self.t.delete_item(Key={"pk": pk, "sk": sk})

    def update_existing(self, pk: str, sk: str, expression: str, values: dict | None = None, names: dict | None = None) -> None:
        """Updates an item if it exists. Never creates one: a write racing a deletion must not resurrect it."""
        kwargs: dict[str, Any] = {
            "Key": {"pk": pk, "sk": sk}, "UpdateExpression": expression, "ConditionExpression": "attribute_exists(pk)",
        }
        if values:
            kwargs["ExpressionAttributeValues"] = values
        if names:
            kwargs["ExpressionAttributeNames"] = names
        try:
            self.t.update_item(**kwargs)
        except ClientError as exc:
            if _code(exc) != "ConditionalCheckFailedException":
                raise

    def put(self, item: dict) -> dict:
        return {"Put": {"TableName": self.name, "Item": item}}

    def put_new(self, item: dict) -> dict:
        return {"Put": {"TableName": self.name, "Item": item, "ConditionExpression": "attribute_not_exists(pk)"}}

    def remove(self, pk: str, sk: str, *, must_exist: bool = False) -> dict:
        op: dict[str, Any] = {"TableName": self.name, "Key": {"pk": pk, "sk": sk}}
        if must_exist:
            op["ConditionExpression"] = "attribute_exists(pk)"
        return {"Delete": op}

    def transact(self, items: builtins.list[dict]) -> bool:
        """True if the transaction was applied, False if one of its conditions no longer held."""
        try:
            self.client.transact_write_items(TransactItems=items)
            return True
        except ClientError as exc:
            if _lost_race(exc):
                return False
            raise


def _hydrate(item: dict) -> RecipeOut:
    decisions = {k: DecisionOut(**v) for k, v in item.get("decisions", {}).items()}
    checked = item.get("checked", {})
    step = item.get("cooking_step")
    return RecipeOut(
        **{**json.loads(item["original"]), **json.loads(item.get("edits", "{}"))},
        status=item["status"],
        favorite=bool(item.get("favorite", False)),
        decisions=decisions,
        checked=sorted(checked, key=lambda name: checked[name]),
        has_video="upload_id" in item,
        cooking_step=int(step) if step is not None else None,
        created_at=item["created_at"],
        deleted_at=item.get("deleted_at"),
    )


class DynamoRecipes:
    def __init__(self, table: Table):
        self.db = table

    def create_owner(self, owner_id: str, samples: builtins.list[Recipe]) -> None:
        pk = _owner(owner_id)
        if self.db.get(pk, "OWNER"):
            return
        # Samples first, the owner last: an owner that exists is an owner whose setup finished.
        with self.db.t.batch_writer() as batch:
            for position, recipe in enumerate(samples):
                batch.put_item(Item={
                    "pk": pk, "sk": f"R#{recipe.id}", "status": RecipeStatus.READY.value, "original": recipe.model_dump_json(),
                    "edits": "{}", "decisions": {}, "checked": {}, "created_at": now(), "position": position,
                })
        self.db.transact([self.db.put_new({"pk": pk, "sk": "OWNER", "created_at": now(), "session_epoch": 0})])

    def owner_exists(self, owner_id: str) -> bool:
        return self.session_epoch(owner_id) is not None

    def session_epoch(self, owner_id: str) -> int | None:
        item = self.db.get(_owner(owner_id), "OWNER")
        return int(item["session_epoch"]) if item else None

    def end_sessions(self, owner_id: str) -> None:
        self.db.update_existing(_owner(owner_id), "OWNER", "ADD session_epoch :one", {":one": 1})

    def list(self, owner_id: str, *, deleted: bool) -> builtins.list[RecipeOut]:
        items = [i for i in self.db.query(_owner(owner_id), "R#") if ("deleted_at" in i) == deleted]
        uploaded = sorted((i for i in items if "upload_id" in i), key=lambda i: i["created_at"], reverse=True)
        samples = sorted((i for i in items if "upload_id" not in i), key=lambda i: i.get("position", 0))
        return [_hydrate(i) for i in uploaded + samples]

    def get(self, owner_id: str, recipe_id: str) -> RecipeOut | None:
        item = self.db.get(_owner(owner_id), f"R#{recipe_id}")
        return _hydrate(item) if item else None

    def create_draft(self, owner_id: str, recipe: RecipeOut, upload_id: str) -> str:
        upload = self.db.get(f"U#{upload_id}", "UPLOAD")
        if upload is None:
            raise LookupError("upload disappeared")
        if "recipe_id" in upload:
            return upload["recipe_id"]
        document = recipe.model_dump_json(
            exclude={"status", "favorite", "decisions", "checked", "has_video", "cooking_step", "created_at", "deleted_at"}
        )
        created = self.db.transact([
            {"Update": {
                "TableName": self.db.name, "Key": {"pk": f"U#{upload_id}", "sk": "UPLOAD"},
                "UpdateExpression": "SET recipe_id = :r",
                "ConditionExpression": "attribute_exists(pk) AND attribute_not_exists(recipe_id)",
                "ExpressionAttributeValues": {":r": recipe.id},
            }},
            self.db.put_new({
                "pk": _owner(owner_id), "sk": f"R#{recipe.id}", "status": recipe.status.value, "original": document,
                "edits": "{}", "decisions": {}, "checked": {}, "upload_id": upload_id,
                "created_at": recipe.created_at.isoformat(),
            }),
            self.db.remove("UNATTACHED", f"{upload['created_at']}#{upload_id}"),
        ])
        if created:
            return recipe.id
        winner = self.db.get(f"U#{upload_id}", "UPLOAD")
        if not winner or "recipe_id" not in winner:
            raise LookupError("upload disappeared")
        return winner["recipe_id"]

    def save_generated(self, owner_id: str, recipe: Recipe) -> None:
        try:
            self.db.t.update_item(
                Key={"pk": _owner(owner_id), "sk": f"R#{recipe.id}"},
                UpdateExpression="SET original = :o, #s = :ready",
                ConditionExpression="#s = :draft",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={":o": recipe.model_dump_json(), ":ready": "ready", ":draft": "draft"},
            )
        except ClientError as exc:
            if _code(exc) != "ConditionalCheckFailedException":
                raise

    def find_by_upload(self, owner_id: str, upload_id: str) -> str | None:
        upload = self.db.get(f"U#{upload_id}", "UPLOAD")
        return upload.get("recipe_id") if upload and upload["owner_id"] == owner_id else None

    def upload_id_for(self, owner_id: str, recipe_id: str) -> str | None:
        item = self.db.get(_owner(owner_id), f"R#{recipe_id}")
        return item.get("upload_id") if item else None

    def patch(self, owner_id: str, recipe_id: str, patch: RecipePatch) -> None:
        pk, sk = _owner(owner_id), f"R#{recipe_id}"
        changes = patch.model_dump(exclude_unset=True)
        restore = changes.pop("deleted", None) is False
        for _ in range(5):
            item = self.db.get(pk, sk)
            if item is None:
                return
            before = item.get("edits", "{}")
            try:
                self.db.t.update_item(
                    Key={"pk": pk, "sk": sk},
                    UpdateExpression="SET edits = :new" + (" REMOVE deleted_at" if restore else ""),
                    ConditionExpression="edits = :old",
                    ExpressionAttributeValues={":new": json.dumps({**json.loads(before), **changes}), ":old": before},
                )
                return
            except ClientError as exc:
                if _code(exc) != "ConditionalCheckFailedException":
                    raise
        raise RuntimeError("recipe edits kept changing underneath us")

    def soft_delete(self, owner_id: str, recipe_id: str) -> None:
        self.db.update_existing(_owner(owner_id), f"R#{recipe_id}", "SET deleted_at = if_not_exists(deleted_at, :t)", {":t": now()})

    def purge(self, owner_id: str, recipe_id: str) -> None:
        pk = _owner(owner_id)
        for pointer in [p for p in self.db.query(pk, "J#") if p["recipe_id"] == recipe_id]:
            job_id = pointer["sk"][2:]
            for key in ((f"J#{job_id}", "JOB"), ("QUEUE", f"J#{job_id}"), ("RUNNING", f"J#{job_id}"), (pk, pointer["sk"])):
                self.db.delete(*key)
        self.db.delete(pk, f"A#{recipe_id}")
        for collection in self.db.query(pk, "C#"):
            if recipe_id in collection.get("members", {}):
                self.db.update_existing(pk, collection["sk"], "REMOVE members.#r", names={"#r": recipe_id})
        self.db.delete(pk, f"R#{recipe_id}")

    def set_favorite(self, owner_id: str, recipe_id: str, favorite: bool) -> None:
        self.db.update_existing(_owner(owner_id), f"R#{recipe_id}", "SET favorite = :f", {":f": favorite})

    def set_cooking_step(self, owner_id: str, recipe_id: str, step: int | None) -> None:
        pk, sk = _owner(owner_id), f"R#{recipe_id}"
        if step is None:
            self.db.update_existing(pk, sk, "REMOVE cooking_step")
        else:
            self.db.update_existing(pk, sk, "SET cooking_step = :s", {":s": step})

    def set_checked(self, owner_id: str, recipe_id: str, ingredient: str, checked: bool) -> None:
        pk, sk = _owner(owner_id), f"R#{recipe_id}"
        if checked:
            self.db.update_existing(pk, sk, "SET checked.#i = if_not_exists(checked.#i, :t)", {":t": now()}, {"#i": ingredient})
        else:
            self.db.update_existing(pk, sk, "REMOVE checked.#i", names={"#i": ingredient})

    def clear_checked(self, owner_id: str, recipe_id: str) -> None:
        self.db.update_existing(_owner(owner_id), f"R#{recipe_id}", "SET checked = :empty", {":empty": {}})

    def set_decision(self, owner_id: str, recipe_id: str, interpretation_id: str, decision: DecisionOut | None) -> None:
        pk, sk = _owner(owner_id), f"R#{recipe_id}"
        names = {"#i": interpretation_id}
        if decision is None:
            self.db.update_existing(pk, sk, "REMOVE decisions.#i", names=names)
        else:
            self.db.update_existing(pk, sk, "SET decisions.#i = :d", {":d": decision.model_dump(mode="json")}, names)


class DynamoCollections:
    def __init__(self, table: Table):
        self.db = table

    def _out(self, owner_id: str, item: dict, live: set[str]) -> CollectionOut:
        members = item.get("members", {})
        ordered = sorted((r for r in members if r in live), key=lambda r: members[r])
        return CollectionOut(id=item["sk"][2:], name=item["name"], recipe_ids=ordered)

    def _live(self, owner_id: str) -> set[str]:
        return {i["sk"][2:] for i in self.db.query(_owner(owner_id), "R#") if "deleted_at" not in i}

    def list(self, owner_id: str) -> builtins.list[CollectionOut]:
        live = self._live(owner_id)
        items = sorted(self.db.query(_owner(owner_id), "C#"), key=lambda i: i["created_at"])
        return [self._out(owner_id, i, live) for i in items]

    def get(self, owner_id: str, collection_id: str) -> CollectionOut | None:
        item = self.db.get(_owner(owner_id), f"C#{collection_id}")
        return self._out(owner_id, item, self._live(owner_id)) if item else None

    def create(self, owner_id: str, name: str) -> CollectionOut:
        collection_id = uuid.uuid4().hex
        self.db.t.put_item(Item={"pk": _owner(owner_id), "sk": f"C#{collection_id}", "name": name, "members": {}, "created_at": now()})
        return CollectionOut(id=collection_id, name=name, recipe_ids=[])

    def delete(self, owner_id: str, collection_id: str) -> None:
        self.db.delete(_owner(owner_id), f"C#{collection_id}")

    def set_member(self, owner_id: str, collection_id: str, recipe_id: str, member: bool) -> None:
        pk, sk, names = _owner(owner_id), f"C#{collection_id}", {"#r": recipe_id}
        if member:
            self.db.update_existing(pk, sk, "SET members.#r = if_not_exists(members.#r, :t)", {":t": now()}, names)
        else:
            self.db.update_existing(pk, sk, "REMOVE members.#r", names=names)


class DynamoUploads:
    def __init__(self, table: Table):
        self.db = table

    def create(self, upload: Upload) -> None:
        created = upload.created_at.isoformat(timespec="microseconds")
        item = {
            "pk": f"U#{upload.id}", "sk": "UPLOAD", "owner_id": upload.owner_id, "filename": upload.filename,
            "content_type": upload.content_type, "size": upload.size, "created_at": created,
        }
        if upload.sha256:
            item["sha256"] = upload.sha256
        self.db.transact([self.db.put_new(item), self.db.put({"pk": "UNATTACHED", "sk": f"{created}#{upload.id}"})])

    def get(self, upload_id: str) -> Upload | None:
        item = self.db.get(f"U#{upload_id}", "UPLOAD")
        if item is None:
            return None
        return Upload(
            id=upload_id, owner_id=item["owner_id"], filename=item["filename"], content_type=item["content_type"],
            size=int(item["size"]), sha256=item.get("sha256"), created_at=datetime.fromisoformat(item["created_at"]),
        )

    def mark_stored(self, upload_id: str, sha256: str) -> bool:
        try:
            self.db.t.update_item(
                Key={"pk": f"U#{upload_id}", "sk": "UPLOAD"}, UpdateExpression="SET sha256 = :h",
                ConditionExpression="attribute_exists(pk) AND attribute_not_exists(sha256)",
                ExpressionAttributeValues={":h": sha256},
            )
            return True
        except ClientError as exc:
            if _code(exc) != "ConditionalCheckFailedException":
                raise
            return False

    def delete(self, upload_id: str) -> None:
        item = self.db.get(f"U#{upload_id}", "UPLOAD")
        if item is None:
            return
        self.db.delete("UNATTACHED", f"{item['created_at']}#{upload_id}")
        self.db.delete(f"U#{upload_id}", "UPLOAD")

    def release(self, upload_id: str) -> None:
        item = self.db.get(f"U#{upload_id}", "UPLOAD")
        if item:
            self.db.t.put_item(Item={"pk": "UNATTACHED", "sk": f"{item['created_at']}#{upload_id}"})

    def unattached_before(self, cutoff: datetime) -> builtins.list[str]:
        limit = cutoff.isoformat(timespec="microseconds")
        return [i["sk"].split("#", 1)[1] for i in self.db.query("UNATTACHED") if i["sk"].split("#", 1)[0] < limit]


class DynamoJobs:
    def __init__(self, table: Table):
        self.db = table

    def _out(self, job: dict, title: str) -> JobOut:
        return JobOut(
            id=job["pk"][2:], recipe_id=job["recipe_id"], recipe_title=title, status=job["status"],
            stages=json.loads(job["stages"]), error=json.loads(job["error"]) if job.get("error") else None,
            attempt=int(job["attempt"]), created_at=job["created_at"], updated_at=job["updated_at"],
        )

    def _recipe(self, owner_id: str, recipe_id: str) -> RecipeOut | None:
        item = self.db.get(_owner(owner_id), f"R#{recipe_id}")
        return _hydrate(item) if item else None

    def create_or_get_active(
        self, owner_id: str, recipe_id: str, stages: builtins.list[StageOut], *, allow_cloud: bool
    ) -> tuple[JobOut, bool]:
        pk = _owner(owner_id)
        for _ in range(5):
            lock = self.db.get(pk, f"A#{recipe_id}")
            if lock:
                existing = self.get(owner_id, lock["job_id"])
                if existing:
                    return existing, False
            job_id, ts = uuid.uuid4().hex, now()
            job = {
                "pk": f"J#{job_id}", "sk": "JOB", "owner_id": owner_id, "recipe_id": recipe_id, "status": "queued",
                "stages": _dump_stages(stages), "attempt": 1, "allow_cloud": allow_cloud, "created_at": ts, "updated_at": ts,
            }
            if self.db.transact([
                self.db.put_new({"pk": pk, "sk": f"A#{recipe_id}", "job_id": job_id}),
                self.db.put_new(job),
                self.db.put({"pk": pk, "sk": f"J#{job_id}", "recipe_id": recipe_id}),
                self.db.put({"pk": "QUEUE", "sk": f"J#{job_id}", "queued_at": ts}),
            ]):
                return self.get(owner_id, job_id), True  # type: ignore[return-value]
        raise RuntimeError("could not create or find the active job")

    def get(self, owner_id: str, job_id: str) -> JobOut | None:
        job = self.db.get(f"J#{job_id}", "JOB")
        if job is None or job["owner_id"] != owner_id:
            return None
        recipe = self._recipe(owner_id, job["recipe_id"])
        return self._out(job, recipe.title) if recipe else None

    def list(self, owner_id: str) -> builtins.list[JobOut]:
        pk = _owner(owner_id)
        titles = {i["sk"][2:]: _hydrate(i).title for i in self.db.query(pk, "R#") if "deleted_at" not in i}
        out = []
        for pointer in self.db.query(pk, "J#"):
            if pointer["recipe_id"] not in titles:
                continue
            job = self.db.get(f"J#{pointer['sk'][2:]}", "JOB")
            if job:
                out.append(self._out(job, titles[pointer["recipe_id"]]))
        return sorted(out, key=lambda j: j.created_at, reverse=True)

    def requeue(self, owner_id: str, job_id: str, *, allow_cloud: bool) -> bool:
        job = self.db.get(f"J#{job_id}", "JOB")
        if job is None or job["owner_id"] != owner_id or job["status"] not in ("failed", "blocked"):
            return False
        stages = [StageOut(**s) for s in json.loads(job["stages"])]
        for stage in stages:
            if stage.status is not StageStatus.DONE:
                stage.status = StageStatus.PENDING
        ts = now()
        renewed = {k: v for k, v in job.items() if k != "error"} | {
            "status": "queued", "stages": _dump_stages(stages), "attempt": int(job["attempt"]) + 1,
            "allow_cloud": allow_cloud, "recoveries": 0, "updated_at": ts,
        }
        return self.db.transact([
            self.db.put_new({"pk": _owner(owner_id), "sk": f"A#{job['recipe_id']}", "job_id": job_id}),
            {"Put": {
                "TableName": self.db.name, "Item": renewed,
                "ConditionExpression": "attribute_exists(pk) AND updated_at = :seen",
                "ExpressionAttributeValues": {":seen": job["updated_at"]},
            }},
            self.db.put({"pk": "QUEUE", "sk": f"J#{job_id}", "queued_at": ts}),
        ])

    def claim_next(self) -> ClaimedJob | None:
        for pointer in sorted(self.db.query("QUEUE"), key=lambda p: p["queued_at"]):
            job_id = pointer["sk"][2:]
            job = self.db.get(f"J#{job_id}", "JOB")
            if job is None:
                self.db.delete("QUEUE", pointer["sk"])
                continue
            if self.db.transact([
                self.db.remove("QUEUE", pointer["sk"], must_exist=True),
                self.db.put({"pk": "RUNNING", "sk": pointer["sk"]}),
                {"Update": {
                    "TableName": self.db.name, "Key": {"pk": f"J#{job_id}", "sk": "JOB"},
                    "UpdateExpression": "SET #s = :running, updated_at = :t",
                    "ConditionExpression": "#s = :queued",
                    "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":running": "running", ":queued": "queued", ":t": now()},
                }},
            ]):
                stages = [StageOut(**s) for s in json.loads(job["stages"])]
                return ClaimedJob(job_id, job["owner_id"], job["recipe_id"], stages, bool(job["allow_cloud"]))
        return None

    def save_progress(
        self, job_id: str, status: JobStatus, stages: builtins.list[StageOut], error: JobError | None
    ) -> None:
        job = self.db.get(f"J#{job_id}", "JOB")
        if job is None:
            return  # the recipe was permanently deleted while the job ran
        item = {k: v for k, v in job.items() if k != "error"} | {
            "status": status.value, "stages": _dump_stages(stages), "updated_at": now(),
        }
        if error:
            item["error"] = error.model_dump_json()
        ops: builtins.list[dict] = [{"Put": {
            "TableName": self.db.name, "Item": item, "ConditionExpression": "attribute_exists(pk)",
        }}]
        if status not in (JobStatus.QUEUED, JobStatus.RUNNING):
            ops += [
                self.db.remove("RUNNING", f"J#{job_id}"),
                self.db.remove("QUEUE", f"J#{job_id}"),
                self.db.remove(_owner(job["owner_id"]), f"A#{job['recipe_id']}"),
            ]
        for attempt in range(5):
            if self.db.transact(ops):
                return
            if self.db.get(f"J#{job_id}", "JOB") is None:
                return  # deleted while we were writing
            time.sleep(0.05 * 2**attempt)
        raise RuntimeError("job progress could not be saved")

    def is_active(self, owner_id: str, recipe_id: str) -> bool:
        return self.db.get(_owner(owner_id), f"A#{recipe_id}") is not None

    def recover_interrupted(self) -> int:
        count = 0
        for pointer in list(self.db.query("RUNNING")):
            job_id = pointer["sk"][2:]
            job = self.db.get(f"J#{job_id}", "JOB")
            if job and int(job.get("recoveries", 0)) >= MAX_RECOVERIES:
                stages = [StageOut(**s) for s in json.loads(job["stages"])]
                for stage in stages:
                    if stage.status is StageStatus.RUNNING:
                        stage.status = StageStatus.FAILED
                self.save_progress(job_id, JobStatus.FAILED, stages, INTERRUPTED_REPEATEDLY)
                continue
            ts = now()
            if self.db.transact([
                self.db.remove("RUNNING", pointer["sk"], must_exist=True),
                self.db.put({"pk": "QUEUE", "sk": pointer["sk"], "queued_at": ts}),
                {"Update": {
                    "TableName": self.db.name, "Key": {"pk": f"J#{job_id}", "sk": "JOB"},
                    "UpdateExpression": "SET #s = :queued, updated_at = :t ADD recoveries :one",
                    "ConditionExpression": "attribute_exists(pk)",
                    "ExpressionAttributeNames": {"#s": "status"},
                    "ExpressionAttributeValues": {":queued": "queued", ":t": ts, ":one": 1},
                }},
            ]):
                count += 1
            else:
                self.db.delete("RUNNING", pointer["sk"])
        return count


def _dump_stages(stages: builtins.list[StageOut]) -> str:
    return json.dumps([s.model_dump(mode="json") for s in stages])


class DynamoUsage:
    def __init__(self, table: Table):
        self.db = table

    def consume(self, key: str, day: str, limit: int) -> bool:
        if limit <= 0:
            return False
        try:
            self.db.t.update_item(
                Key={"pk": f"USAGE#{key}", "sk": day},
                UpdateExpression="ADD #c :one SET expires = if_not_exists(expires, :exp)",
                ConditionExpression="attribute_not_exists(#c) OR #c < :limit",
                ExpressionAttributeNames={"#c": "count"},
                ExpressionAttributeValues={":one": 1, ":limit": limit, ":exp": int(time.time()) + 3 * 86400},
            )
            return True
        except ClientError as exc:
            if _code(exc) != "ConditionalCheckFailedException":
                raise
            return False
