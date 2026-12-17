"""One response envelope for every endpoint, including errors."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException

from app.core.errors import AppError

logger = logging.getLogger(__name__)


class ApiError(BaseModel):
    code: str
    message: str


class ApiResponse[T](BaseModel):
    success: bool
    data: T | None = None
    error: ApiError | None = None


def ok[T](data: T) -> ApiResponse[T]:
    return ApiResponse[T](success=True, data=data)


def _fail(status: int, code: str, message: str, headers: dict | None = None) -> JSONResponse:
    body = ApiResponse[None](success=False, error=ApiError(code=code, message=message))
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError) -> JSONResponse:
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return _fail(exc.status, exc.code, exc.message, headers)

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        return _fail(exc.status_code, f"http_{exc.status_code}", str(exc.detail), exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Field locations only: submitted values may contain private family content.
        fields = ", ".join(".".join(map(str, e["loc"])) for e in exc.errors())
        return _fail(422, "validation_error", f"Invalid request fields: {fields}")

    @app.exception_handler(Exception)
    async def unhandled_error(_: Request, exc: Exception) -> JSONResponse:
        logger.error("Unhandled %s", type(exc).__name__)
        return _fail(500, "internal_error", "An unexpected error occurred.")
