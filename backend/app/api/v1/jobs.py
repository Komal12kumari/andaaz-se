from fastapi import APIRouter, Response, status

from app.api.deps import Owner, Services
from app.core.config import AppMode
from app.core.errors import Conflict, NotFound
from app.core.responses import ApiResponse, ok
from app.models.api import JobCreate, JobOut, JobStatus, RecipeStatus
from app.services.quota import Paid
from app.workflows.pipeline import initial_stages

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=ApiResponse[list[JobOut]])
def list_jobs(owner: Owner, services: Services):
    return ok(services.jobs.list(owner))


@router.post("", response_model=ApiResponse[JobOut], status_code=status.HTTP_201_CREATED)
def create_job(body: JobCreate, owner: Owner, services: Services, response: Response):
    recipe = services.recipes.get(owner, body.recipe_id)
    if recipe is None or recipe.deleted_at is not None:
        raise NotFound("That recipe doesn’t exist.")
    if not recipe.has_video:
        raise Conflict("This recipe has no video to process.", code="no_video")
    if recipe.status is RecipeStatus.READY:
        raise Conflict("This recipe has already been generated.", code="already_generated")
    if services.settings.app_mode is not AppMode.DEMO and not any(
        j.recipe_id == recipe.id and j.status in (JobStatus.QUEUED, JobStatus.RUNNING) for j in services.jobs.list(owner)
    ):
        services.quota.spend(owner, Paid.VIDEO)
    job, created = services.jobs.create_or_get_active(
        owner, recipe.id, initial_stages(services.pipeline), allow_cloud=services.settings.app_mode is not AppMode.DEMO
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return ok(job)


@router.get("/{job_id}", response_model=ApiResponse[JobOut])
def get_job(job_id: str, owner: Owner, services: Services):
    job = services.jobs.get(owner, job_id)
    if job is None:
        raise NotFound("That job doesn’t exist.")
    return ok(job)


@router.post("/{job_id}/retry", response_model=ApiResponse[JobOut])
def retry_job(job_id: str, owner: Owner, services: Services):
    job = services.jobs.get(owner, job_id)
    if job is None:
        raise NotFound("That job doesn’t exist.")
    if services.settings.app_mode is not AppMode.DEMO and job.status in (JobStatus.FAILED, JobStatus.BLOCKED):
        services.quota.spend(owner, Paid.VIDEO)
    if not services.jobs.requeue(owner, job_id, allow_cloud=services.settings.app_mode is not AppMode.DEMO):
        raise Conflict("This job can’t be retried right now. It may already be running.", code="not_retryable")
    return ok(services.jobs.get(owner, job_id))
