"""Runs queued jobs in the background. State lives in the job repository, so a restart loses nothing."""

import asyncio
import logging
import threading
import time

from app.ai.errors import Interrupted
from app.models.api import JobError, JobStatus, StageStatus
from app.repositories.base import ClaimedJob, JobRepository
from app.workflows.pipeline import Stage, StageFailed, initial_stages

logger = logging.getLogger(__name__)

RECOVER_EVERY_SECONDS = 60


def run_job(job: ClaimedJob, jobs: JobRepository, pipeline: list[Stage], stop: threading.Event | None = None) -> None:
    stop = stop or threading.Event()
    by_key = {s.key: s for s in pipeline}
    stages = job.stages
    if [s.key for s in stages] != list(by_key):
        stages = initial_stages(pipeline)  # the job was created by an older version of the pipeline
    for state in stages:
        if state.status is StageStatus.DONE:
            continue
        stage = by_key[state.key]
        # A cloud stage also needs the job itself to have been started, or retried, while AI was switched on.
        if stage.run is None or (stage.cloud and not job.allow_cloud):
            state.status = StageStatus.UNAVAILABLE
            jobs.save_progress(job.id, JobStatus.BLOCKED, stages, None)
            return
        state.status = StageStatus.RUNNING
        jobs.save_progress(job.id, JobStatus.RUNNING, stages, None)
        try:
            stage.run(job, stop)
        except Interrupted:
            return  # left as running; recover_interrupted() requeues it on the next start
        except StageFailed as exc:
            state.status = StageStatus.FAILED
            jobs.save_progress(job.id, JobStatus.FAILED, stages, JobError(code=exc.code, message=exc.message))
            return
        except Exception as exc:
            # Log the type only: exception text can contain paths or family content.
            logger.error("Job %s stage %s raised %s", job.id, state.key, type(exc).__name__)
            state.status = StageStatus.FAILED
            jobs.save_progress(
                job.id, JobStatus.FAILED, stages,
                JobError(code="internal_error", message="Something went wrong during this stage. You can retry it."),
            )
            return
        state.status = StageStatus.DONE
    jobs.save_progress(job.id, JobStatus.SUCCEEDED, stages, None)


class Worker:
    def __init__(self, jobs: JobRepository, pipeline: list[Stage], poll_seconds: float = 1.0):
        self.jobs = jobs
        self.pipeline = pipeline
        self.poll_seconds = poll_seconds
        self._wake = asyncio.Event()
        self._task: asyncio.Task | None = None
        self._stopping = False
        self._stop_event = threading.Event()

    def start(self) -> None:
        self.jobs.recover_interrupted()
        self._task = asyncio.create_task(self._loop(), name="job-worker")

    async def stop(self) -> None:
        self._stopping = True
        self._stop_event.set()
        self._wake.set()
        if self._task:
            await self._task

    async def _loop(self) -> None:
        check_at = time.monotonic() + RECOVER_EVERY_SECONDS
        while not self._stopping:
            try:
                job = await asyncio.to_thread(self.jobs.claim_next)
                if job:
                    await asyncio.to_thread(run_job, job, self.jobs, self.pipeline, self._stop_event)
                    continue
                if time.monotonic() >= check_at:
                    # This is the only worker and it is idle, so a job still marked running lost its last write.
                    await asyncio.to_thread(self.jobs.recover_interrupted)
                    check_at = time.monotonic() + RECOVER_EVERY_SECONDS
            except Exception as exc:
                logger.error("Job worker error: %s", type(exc).__name__)
                check_at = 0
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self.poll_seconds)
            except TimeoutError:
                pass
            self._wake.clear()
