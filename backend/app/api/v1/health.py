from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.config import AppMode, Settings, get_settings
from app.core.responses import ApiResponse, ok

router = APIRouter(tags=["health"])


class HealthStatus(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    mode: AppMode
    # True when the server is configured to process videos with AI (mode says with what).
    # It reports configuration only; it does not prove the credentials work.
    ai_processing_available: bool
    # True when people sign in with an account. Otherwise each browser gets its own anonymous cookbook.
    accounts: bool
    sign_up_open: bool


@router.get("/health", response_model=ApiResponse[HealthStatus])
def health(settings: Settings = Depends(get_settings)) -> ApiResponse[HealthStatus]:
    return ok(
        HealthStatus(
            status="ok",
            service="virasat-ai",
            version="0.1.0",
            mode=settings.app_mode,
            ai_processing_available=settings.app_mode is not AppMode.DEMO,
            accounts=settings.auth_backend == "cognito",
            sign_up_open=settings.auth_backend == "cognito" and settings.cognito_allow_sign_up,
        )
    )
