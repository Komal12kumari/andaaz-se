"""SQLite implementations of the repository interfaces, for local development."""

from __future__ import annotations

import builtins
import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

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

SCHEMA = """
CREATE TABLE IF NOT EXISTS owners (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    session_epoch INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS usage (
    key TEXT NOT NULL,
    day TEXT NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (key, day)
);
CREATE TABLE IF NOT EXISTS uploads (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size INTEGER NOT NULL,
    sha256 TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS recipes (
    owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
    id TEXT NOT NULL,
    status TEXT NOT NULL,
    -- The recipe as generated or seeded. Never modified by family edits.
    original TEXT NOT NULL,
    -- Family edits, overlaid on `original` when read.
    edits TEXT NOT NULL DEFAULT '{}',
    upload_id TEXT UNIQUE REFERENCES uploads(id),
    favorite INTEGER NOT NULL DEFAULT 0,
    cooking_step INTEGER,
    created_at TEXT NOT NULL,
    deleted_at TEXT,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (owner_id, id)
);
CREATE TABLE IF NOT EXISTS decisions (
    owner_id TEXT NOT NULL,
    recipe_id TEXT NOT NULL,
    interpretation_id TEXT NOT NULL,
    status TEXT NOT NULL,
    value TEXT,
    PRIMARY KEY (owner_id, recipe_id, interpretation_id),
    FOREIGN KEY (owner_id, recipe_id) REFERENCES recipes(owner_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS checked_ingredients (
    owner_id TEXT NOT NULL,
    recipe_id TEXT NOT NULL,
    ingredient TEXT NOT NULL,
    PRIMARY KEY (owner_id, recipe_id, ingredient),
    FOREIGN KEY (owner_id, recipe_id) REFERENCES recipes(owner_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS collections (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES owners(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS collection_recipes (
    collection_id TEXT NOT NULL REFERENCES collections(id) ON DELETE CASCADE,
    owner_id TEXT NOT NULL,
    recipe_id TEXT NOT NULL,
    PRIMARY KEY (collection_id, recipe_id),
    FOREIGN KEY (owner_id, recipe_id) REFERENCES recipes(owner_id, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    recipe_id TEXT NOT NULL,
    status TEXT NOT NULL,
    stages TEXT NOT NULL,
    error TEXT,
    attempt INTEGER NOT NULL DEFAULT 1,
    -- Whether AI processing was switched on when the user last started or retried this job.
    allow_cloud INTEGER NOT NULL DEFAULT 0,
    recoveries INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (owner_id, recipe_id) REFERENCES recipes(owner_id, id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_job_per_recipe
    ON jobs (owner_id, recipe_id) WHERE status IN ('queued', 'running');
"""


def now() -> str:
    return datetime.now(UTC).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.executescript(SCHEMA)
            # Columns added after a database may already exist on someone's disk.
            for table, column, definition in (
                ("jobs", "allow_cloud", "INTEGER NOT NULL DEFAULT 0"),
                ("owners", "session_epoch", "INTEGER NOT NULL DEFAULT 0"),
                ("recipes", "cooking_step", "INTEGER"),
                ("jobs", "recoveries", "INTEGER NOT NULL DEFAULT 0"),
            ):
                if column not in {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def tx(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()


class SqliteRecipes:
    def __init__(self, db: Database):
        self.db = db

    def create_owner(self, owner_id: str, samples: builtins.list[Recipe]) -> None:
        with self.db.tx(write=True) as c:
            c.execute("INSERT INTO owners (id, created_at) VALUES (?, ?)", (owner_id, now()))
            c.executemany(
                "INSERT INTO recipes (owner_id, id, status, original, created_at, position) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (owner_id, r.id, RecipeStatus.READY, r.model_dump_json(), now(), i)
                    for i, r in enumerate(samples)
                ],
            )

    def owner_exists(self, owner_id: str) -> bool:
        return self.session_epoch(owner_id) is not None

    def session_epoch(self, owner_id: str) -> int | None:
        with self.db.tx() as c:
            row = c.execute("SELECT session_epoch FROM owners WHERE id = ?", (owner_id,)).fetchone()
            return row["session_epoch"] if row else None

    def end_sessions(self, owner_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute("UPDATE owners SET session_epoch = session_epoch + 1 WHERE id = ?", (owner_id,))

    def set_cooking_step(self, owner_id: str, recipe_id: str, step: int | None) -> None:
        with self.db.tx(write=True) as c:
            c.execute("UPDATE recipes SET cooking_step = ? WHERE owner_id = ? AND id = ?", (step, owner_id, recipe_id))

    def _hydrate(self, c: sqlite3.Connection, row: sqlite3.Row) -> RecipeOut:
        key = (row["owner_id"], row["id"])
        decisions = {
            d["interpretation_id"]: DecisionOut(status=d["status"], value=d["value"])
            for d in c.execute("SELECT * FROM decisions WHERE owner_id = ? AND recipe_id = ?", key)
        }
        checked = [
            x["ingredient"]
            for x in c.execute(
                "SELECT ingredient FROM checked_ingredients WHERE owner_id = ? AND recipe_id = ? ORDER BY rowid", key
            )
        ]
        return RecipeOut(
            **{**json.loads(row["original"]), **json.loads(row["edits"])},
            status=row["status"],
            favorite=bool(row["favorite"]),
            decisions=decisions,
            checked=checked,
            has_video=row["upload_id"] is not None,
            cooking_step=row["cooking_step"],
            created_at=row["created_at"],
            deleted_at=row["deleted_at"],
        )

    def list(self, owner_id: str, *, deleted: bool) -> builtins.list[RecipeOut]:
        with self.db.tx() as c:
            rows = c.execute(
                f"""SELECT * FROM recipes
                    WHERE owner_id = ? AND deleted_at IS {'NOT NULL' if deleted else 'NULL'}
                    ORDER BY (upload_id IS NULL), CASE WHEN upload_id IS NULL THEN position END, created_at DESC""",
                (owner_id,),
            ).fetchall()
            return [self._hydrate(c, r) for r in rows]

    def get(self, owner_id: str, recipe_id: str) -> RecipeOut | None:
        with self.db.tx() as c:
            row = c.execute("SELECT * FROM recipes WHERE owner_id = ? AND id = ?", (owner_id, recipe_id)).fetchone()
            return self._hydrate(c, row) if row else None

    def create_draft(self, owner_id: str, recipe: RecipeOut, upload_id: str) -> str:
        document = recipe.model_dump_json(
            exclude={"status", "favorite", "decisions", "checked", "has_video", "cooking_step", "created_at", "deleted_at"}
        )
        # One write transaction, so two identical requests arriving together still create one recipe.
        with self.db.tx(write=True) as c:
            row = c.execute("SELECT id FROM recipes WHERE upload_id = ?", (upload_id,)).fetchone()
            if row:
                return row["id"]
            c.execute(
                "INSERT INTO recipes (owner_id, id, status, original, upload_id, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (owner_id, recipe.id, recipe.status, document, upload_id, recipe.created_at.isoformat()),
            )
            return recipe.id

    def save_generated(self, owner_id: str, recipe: Recipe) -> None:
        with self.db.tx(write=True) as c:
            c.execute(
                "UPDATE recipes SET original = ?, status = 'ready' WHERE owner_id = ? AND id = ? AND status = 'draft'",
                (recipe.model_dump_json(), owner_id, recipe.id),
            )

    def find_by_upload(self, owner_id: str, upload_id: str) -> str | None:
        with self.db.tx() as c:
            row = c.execute(
                "SELECT id FROM recipes WHERE owner_id = ? AND upload_id = ?", (owner_id, upload_id)
            ).fetchone()
            return row["id"] if row else None

    def upload_id_for(self, owner_id: str, recipe_id: str) -> str | None:
        with self.db.tx() as c:
            row = c.execute(
                "SELECT upload_id FROM recipes WHERE owner_id = ? AND id = ?", (owner_id, recipe_id)
            ).fetchone()
            return row["upload_id"] if row else None

    def patch(self, owner_id: str, recipe_id: str, patch: RecipePatch) -> None:
        changes = patch.model_dump(exclude_unset=True)
        restore = changes.pop("deleted", None) is False
        with self.db.tx(write=True) as c:
            row = c.execute("SELECT edits FROM recipes WHERE owner_id = ? AND id = ?", (owner_id, recipe_id)).fetchone()
            if row is None:
                return
            edits = {**json.loads(row["edits"]), **changes}
            c.execute(
                "UPDATE recipes SET edits = ? WHERE owner_id = ? AND id = ?", (json.dumps(edits), owner_id, recipe_id)
            )
            if restore:
                c.execute("UPDATE recipes SET deleted_at = NULL WHERE owner_id = ? AND id = ?", (owner_id, recipe_id))

    def soft_delete(self, owner_id: str, recipe_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute(
                "UPDATE recipes SET deleted_at = COALESCE(deleted_at, ?) WHERE owner_id = ? AND id = ?",
                (now(), owner_id, recipe_id),
            )

    def purge(self, owner_id: str, recipe_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute("DELETE FROM recipes WHERE owner_id = ? AND id = ?", (owner_id, recipe_id))

    def set_favorite(self, owner_id: str, recipe_id: str, favorite: bool) -> None:
        with self.db.tx(write=True) as c:
            c.execute("UPDATE recipes SET favorite = ? WHERE owner_id = ? AND id = ?", (favorite, owner_id, recipe_id))

    def set_checked(self, owner_id: str, recipe_id: str, ingredient: str, checked: bool) -> None:
        sql = (
            "INSERT OR IGNORE INTO checked_ingredients VALUES (?, ?, ?)"
            if checked
            else "DELETE FROM checked_ingredients WHERE owner_id = ? AND recipe_id = ? AND ingredient = ?"
        )
        with self.db.tx(write=True) as c:
            c.execute(sql, (owner_id, recipe_id, ingredient))

    def clear_checked(self, owner_id: str, recipe_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute("DELETE FROM checked_ingredients WHERE owner_id = ? AND recipe_id = ?", (owner_id, recipe_id))

    def set_decision(
        self, owner_id: str, recipe_id: str, interpretation_id: str, decision: DecisionOut | None
    ) -> None:
        with self.db.tx(write=True) as c:
            if decision is None:
                c.execute(
                    "DELETE FROM decisions WHERE owner_id = ? AND recipe_id = ? AND interpretation_id = ?",
                    (owner_id, recipe_id, interpretation_id),
                )
            else:
                c.execute(
                    "INSERT OR REPLACE INTO decisions VALUES (?, ?, ?, ?, ?)",
                    (owner_id, recipe_id, interpretation_id, decision.status, decision.value),
                )


class SqliteCollections:
    def __init__(self, db: Database):
        self.db = db

    def _members(self, c: sqlite3.Connection, collection_id: str) -> builtins.list[str]:
        rows = c.execute(
            """SELECT cr.recipe_id FROM collection_recipes cr
               JOIN recipes r ON r.owner_id = cr.owner_id AND r.id = cr.recipe_id
               WHERE cr.collection_id = ? AND r.deleted_at IS NULL ORDER BY cr.rowid""",
            (collection_id,),
        )
        return [r["recipe_id"] for r in rows]

    def list(self, owner_id: str) -> builtins.list[CollectionOut]:
        with self.db.tx() as c:
            rows = c.execute("SELECT id, name FROM collections WHERE owner_id = ? ORDER BY rowid", (owner_id,)).fetchall()
            return [CollectionOut(id=r["id"], name=r["name"], recipe_ids=self._members(c, r["id"])) for r in rows]

    def get(self, owner_id: str, collection_id: str) -> CollectionOut | None:
        with self.db.tx() as c:
            r = c.execute(
                "SELECT id, name FROM collections WHERE owner_id = ? AND id = ?", (owner_id, collection_id)
            ).fetchone()
            return CollectionOut(id=r["id"], name=r["name"], recipe_ids=self._members(c, r["id"])) if r else None

    def create(self, owner_id: str, name: str) -> CollectionOut:
        collection = CollectionOut(id=uuid.uuid4().hex, name=name, recipe_ids=[])
        with self.db.tx(write=True) as c:
            c.execute("INSERT INTO collections VALUES (?, ?, ?, ?)", (collection.id, owner_id, name, now()))
        return collection

    def delete(self, owner_id: str, collection_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute("DELETE FROM collections WHERE owner_id = ? AND id = ?", (owner_id, collection_id))

    def set_member(self, owner_id: str, collection_id: str, recipe_id: str, member: bool) -> None:
        with self.db.tx(write=True) as c:
            if member:
                c.execute(
                    "INSERT OR IGNORE INTO collection_recipes VALUES (?, ?, ?)", (collection_id, owner_id, recipe_id)
                )
            else:
                c.execute(
                    "DELETE FROM collection_recipes WHERE collection_id = ? AND owner_id = ? AND recipe_id = ?",
                    (collection_id, owner_id, recipe_id),
                )


class SqliteUploads:
    def __init__(self, db: Database):
        self.db = db

    def create(self, upload: Upload) -> None:
        with self.db.tx(write=True) as c:
            c.execute(
                "INSERT INTO uploads VALUES (?, ?, ?, ?, ?, ?, ?)",
                (upload.id, upload.owner_id, upload.filename, upload.content_type, upload.size, upload.sha256,
                 upload.created_at.isoformat()),
            )

    def get(self, upload_id: str) -> Upload | None:
        with self.db.tx() as c:
            r = c.execute("SELECT * FROM uploads WHERE id = ?", (upload_id,)).fetchone()
            return Upload(**{**dict(r), "created_at": datetime.fromisoformat(r["created_at"])}) if r else None

    def mark_stored(self, upload_id: str, sha256: str) -> bool:
        with self.db.tx(write=True) as c:
            cur = c.execute("UPDATE uploads SET sha256 = ? WHERE id = ? AND sha256 IS NULL", (sha256, upload_id))
            return cur.rowcount == 1

    def delete(self, upload_id: str) -> None:
        with self.db.tx(write=True) as c:
            c.execute("DELETE FROM uploads WHERE id = ?", (upload_id,))

    def release(self, upload_id: str) -> None:
        pass  # an upload no recipe points at is already unattached

    def unattached_before(self, cutoff: datetime) -> builtins.list[str]:
        with self.db.tx() as c:
            rows = c.execute(
                """SELECT id FROM uploads u WHERE u.created_at < ?
                   AND NOT EXISTS (SELECT 1 FROM recipes r WHERE r.upload_id = u.id)""",
                (cutoff.isoformat(),),
            )
            return [r["id"] for r in rows]


_JOB_SELECT = """
    SELECT j.*, COALESCE(json_extract(r.edits, '$.title'), json_extract(r.original, '$.title')) AS recipe_title
    FROM jobs j JOIN recipes r ON r.owner_id = j.owner_id AND r.id = j.recipe_id
"""


def _to_job(row: sqlite3.Row) -> JobOut:
    return JobOut(
        id=row["id"], recipe_id=row["recipe_id"], recipe_title=row["recipe_title"], status=row["status"],
        stages=json.loads(row["stages"]), error=json.loads(row["error"]) if row["error"] else None,
        attempt=row["attempt"], created_at=row["created_at"], updated_at=row["updated_at"],
    )


def _dump_stages(stages: builtins.list[StageOut]) -> str:
    return json.dumps([s.model_dump() for s in stages])


class SqliteJobs:
    def __init__(self, db: Database):
        self.db = db

    def create_or_get_active(
        self, owner_id: str, recipe_id: str, stages: builtins.list[StageOut], *, allow_cloud: bool
    ) -> tuple[JobOut, bool]:
        with self.db.tx(write=True) as c:
            row = c.execute(
                _JOB_SELECT + "WHERE j.owner_id = ? AND j.recipe_id = ? AND j.status IN ('queued', 'running')",
                (owner_id, recipe_id),
            ).fetchone()
            if row:
                return _to_job(row), False
            job_id, ts = uuid.uuid4().hex, now()
            c.execute(
                """INSERT INTO jobs (id, owner_id, recipe_id, status, stages, allow_cloud, created_at, updated_at)
                   VALUES (?, ?, ?, 'queued', ?, ?, ?, ?)""",
                (job_id, owner_id, recipe_id, _dump_stages(stages), allow_cloud, ts, ts),
            )
            return _to_job(c.execute(_JOB_SELECT + "WHERE j.id = ?", (job_id,)).fetchone()), True

    def get(self, owner_id: str, job_id: str) -> JobOut | None:
        with self.db.tx() as c:
            row = c.execute(_JOB_SELECT + "WHERE j.owner_id = ? AND j.id = ?", (owner_id, job_id)).fetchone()
            return _to_job(row) if row else None

    def list(self, owner_id: str) -> builtins.list[JobOut]:
        with self.db.tx() as c:
            rows = c.execute(
                _JOB_SELECT + "WHERE j.owner_id = ? AND r.deleted_at IS NULL ORDER BY j.created_at DESC", (owner_id,)
            )
            return [_to_job(r) for r in rows]

    def requeue(self, owner_id: str, job_id: str, *, allow_cloud: bool) -> bool:
        with self.db.tx(write=True) as c:
            row = c.execute(
                "SELECT stages FROM jobs WHERE owner_id = ? AND id = ? AND status IN ('failed', 'blocked')",
                (owner_id, job_id),
            ).fetchone()
            if row is None:
                return False
            stages = [StageOut(**s) for s in json.loads(row["stages"])]
            for s in stages:
                if s.status is not StageStatus.DONE:
                    s.status = StageStatus.PENDING
            try:
                c.execute(
                    """UPDATE jobs SET status = 'queued', stages = ?, error = NULL, attempt = attempt + 1, recoveries = 0,
                       allow_cloud = ?, updated_at = ? WHERE id = ?""",
                    (_dump_stages(stages), allow_cloud, now(), job_id),
                )
            except sqlite3.IntegrityError:
                return False  # another job for this recipe is already active
            return True

    def claim_next(self) -> ClaimedJob | None:
        with self.db.tx(write=True) as c:
            rows = c.execute(
                """UPDATE jobs SET status = 'running', updated_at = ?
                   WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY updated_at LIMIT 1)
                   RETURNING id, owner_id, recipe_id, stages, allow_cloud""",
                (now(),),
            ).fetchall()
            if not rows:
                return None
            row = rows[0]
            stages = [StageOut(**s) for s in json.loads(row["stages"])]
            return ClaimedJob(row["id"], row["owner_id"], row["recipe_id"], stages, bool(row["allow_cloud"]))

    def save_progress(
        self, job_id: str, status: JobStatus, stages: builtins.list[StageOut], error: JobError | None
    ) -> None:
        with self.db.tx(write=True) as c:
            c.execute(
                "UPDATE jobs SET status = ?, stages = ?, error = ?, updated_at = ? WHERE id = ?",
                (status, _dump_stages(stages), error.model_dump_json() if error else None, now(), job_id),
            )

    def is_active(self, owner_id: str, recipe_id: str) -> bool:
        with self.db.tx() as c:
            row = c.execute(
                "SELECT 1 FROM jobs WHERE owner_id = ? AND recipe_id = ? AND status IN ('queued', 'running')",
                (owner_id, recipe_id),
            ).fetchone()
            return row is not None

    def recover_interrupted(self) -> int:
        with self.db.tx(write=True) as c:
            for row in c.execute(
                "SELECT id, stages FROM jobs WHERE status = 'running' AND recoveries >= ?", (MAX_RECOVERIES,)
            ).fetchall():
                stages = [StageOut(**s) for s in json.loads(row["stages"])]
                for stage in stages:
                    if stage.status is StageStatus.RUNNING:
                        stage.status = StageStatus.FAILED
                c.execute(
                    "UPDATE jobs SET status = 'failed', stages = ?, error = ?, updated_at = ? WHERE id = ?",
                    (_dump_stages(stages), INTERRUPTED_REPEATEDLY.model_dump_json(), now(), row["id"]),
                )
            return c.execute(
                "UPDATE jobs SET status = 'queued', recoveries = recoveries + 1 WHERE status = 'running'"
            ).rowcount


class SqliteUsage:
    def __init__(self, db: Database):
        self.db = db

    def consume(self, key: str, day: str, limit: int) -> bool:
        with self.db.tx(write=True) as c:
            row = c.execute("SELECT count FROM usage WHERE key = ? AND day = ?", (key, day)).fetchone()
            if (row["count"] if row else 0) >= limit:
                return False
            c.execute(
                "INSERT INTO usage VALUES (?, ?, 1) ON CONFLICT (key, day) DO UPDATE SET count = count + 1", (key, day)
            )
            return True
