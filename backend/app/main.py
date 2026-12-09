"""FastAPI application entrypoint for Project Echo."""

from __future__ import annotations

import contextlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    analytics,
    drafts,
    health,
    imports,
    integrations,
    jobs,
    knowledge,
    memory,
    publishing,
    trends,
    users,
)
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.errors import EchoError, ErrorDetail
from app.core.logging import configure_logging
from app.services.job_service import JobService


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = get_settings()
    configure_logging(settings.echo_log_level)
    with contextlib.suppress(Exception), SessionLocal() as db:
        JobService(db=db).recover_interrupted_jobs()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Project Echo API",
        version="0.1.0",
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.echo_cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(EchoError)
    async def echo_error_handler(_: Request, exc: EchoError) -> JSONResponse:
        detail = ErrorDetail(
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": detail.model_dump()},
        )

    app.include_router(health.router, prefix="/api")
    app.include_router(jobs.router, prefix="/api")
    app.include_router(integrations.router, prefix="/api")
    app.include_router(imports.router, prefix="/api")
    app.include_router(memory.router, prefix="/api")
    app.include_router(knowledge.router, prefix="/api")
    app.include_router(drafts.router, prefix="/api")
    app.include_router(publishing.router, prefix="/api")
    app.include_router(analytics.router, prefix="/api")
    app.include_router(trends.router, prefix="/api")
    app.include_router(users.router, prefix="/api")
    return app


app = create_app()
