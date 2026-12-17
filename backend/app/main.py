import logging
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.limits import BodyLimit
from app.api.v1 import auth, collections, health, jobs, media, recipes, session
from app.core.config import Settings, get_settings
from app.core.responses import register_error_handlers
from app.services.container import build_container
from app.workflows.worker import Worker


class RedactSignatures(logging.Filter):
    """Keeps signed media URLs usable only by whoever was given them, not by whoever reads the logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(
                re.sub(r"signature=[^&\s]+", "signature=REDACTED", a) if isinstance(a, str) else a
                for a in record.args
            )
        return True


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        container = build_container(settings)
        container.remove_abandoned_uploads()
        app.state.container = container
        # Every poll of DynamoDB is a billed read.
        poll = 2.0 if settings.database_backend == "dynamodb" else 0.25
        worker = Worker(container.jobs, container.pipeline, poll_seconds=poll)
        worker.start()
        try:
            yield
        finally:
            await worker.stop()

    logging.getLogger("uvicorn.access").addFilter(RedactSignatures())
    app = FastAPI(title="Virasat AI API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(BodyLimit)  # added first, so CORS wraps it and a 413 is readable by the browser
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.dependency_overrides[get_settings] = lambda: settings
    register_error_handlers(app)
    for module in (health, session, auth, recipes, media, jobs, collections):
        app.include_router(module.router, prefix="/api/v1")
    return app


app = create_app()
