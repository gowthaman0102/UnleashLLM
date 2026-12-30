"""FastAPI application factory and application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import (
    RequestIdMiddleware,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.services.accountability_job_manager import (
    recover_orphaned_accountability_runs,
    shutdown_accountability_jobs,
)
from app.services.commitment_job_manager import (
    recover_orphaned_commitment_runs,
    shutdown_commitment_jobs,
)
from app.services.evidence_job_manager import (
    recover_orphaned_evidence_runs,
    shutdown_evidence_jobs,
)
from app.services.report_job_manager import (
    recover_orphaned_reports,
    shutdown_report_jobs,
)
from app.services.worker_registry import shutdown_all, startup_cleanup


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Configure application lifecycle resources."""
    configure_logging()
    startup_cleanup()
    recover_orphaned_commitment_runs()
    recover_orphaned_evidence_runs()
    recover_orphaned_accountability_runs()
    recover_orphaned_reports()
    yield
    shutdown_commitment_jobs(wait=True)
    shutdown_evidence_jobs(wait=True)
    shutdown_accountability_jobs(wait=True)
    shutdown_report_jobs(wait=True)
    shutdown_all()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    is_prod = settings.app_env.strip().lower() == "production"
    application = FastAPI(
        title=settings.app_name,
        description="Evidence-assessment and environmental accountability platform.",
        version=settings.app_version,
        lifespan=lifespan,
        openapi_url=None if is_prod else "/openapi.json",
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
    )
    application.add_middleware(RequestSizeLimitMiddleware)
    application.add_middleware(SecurityHeadersMiddleware)
    application.add_middleware(RequestIdMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-CSRF-Token", "X-Request-ID"],
    )
    register_exception_handlers(application)
    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
