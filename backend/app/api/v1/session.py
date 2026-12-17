from fastapi import APIRouter, status

from app.api.deps import Services
from app.core.responses import ApiResponse, ok
from app.models.api import SessionOut
from app.models.recipe import Recipe

router = APIRouter()


@router.post("/session", tags=["session"], response_model=ApiResponse[SessionOut], status_code=status.HTTP_201_CREATED)
def create_session(services: Services):
    """Starts an anonymous demo session with its own copy of the sample recipes."""
    return ok(SessionOut(token=services.auth.create_session()))


@router.get("/samples", tags=["samples"], response_model=ApiResponse[list[Recipe]])
def list_samples(services: Services):
    """The unmodified sample recipes, for public pages. No session needed."""
    return ok(services.samples)
