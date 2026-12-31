"""Application, database, storage, Redis, and Ollama health/readiness endpoints."""

import logging
import os
from pathlib import Path

from fastapi import APIRouter, Response, status
from sqlalchemy.exc import SQLAlchemyError

from app.ai.ollama_client import get_llm_provider
from app.core.config import ROOT_DIR, settings
from app.core.rate_limiter import auth_rate_limiter
from app.db.session import test_database_connection
from app.schemas.health import LLMHealthResponse, ReadinessResponse

router = APIRouter()
logger = logging.getLogger(__name__)


def _application_info() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }


def _check_storage_ready() -> tuple[bool, dict[str, object]]:
    """Verify required application storage directories exist and are writable."""
    configured_dirs = (
        ("uploads", settings.upload_dir),
        ("reports", settings.report_dir),
        ("extraction_temp", settings.extraction_temp_dir),
    )
    try:
        for _, raw_dir in configured_dirs:
            path = Path(raw_dir)
            if not path.is_absolute():
                path = ROOT_DIR / path
            path.mkdir(parents=True, exist_ok=True)
            if not path.is_dir() or not os.access(path, os.R_OK | os.W_OK):
                return False, {
                    "status": "unhealthy",
                    "detail": "Application storage directory is not readable/writable.",
                }
    except OSError:
        logger.warning("Storage readiness check failed", exc_info=True)
        return False, {
            "status": "unhealthy",
            "detail": "Application storage initialization failed.",
        }
    return True, {
        "status": "healthy",
        "detail": "Persistent upload, report, and temp directories are writable.",
    }


@router.get("/health/live")
def live() -> dict[str, object]:
    """Return application liveness without requiring external dependencies."""
    return {
        "status": "ok",
        "application": _application_info(),
    }


@router.get("/health")
def health(response: Response) -> dict[str, object]:
    """Test PostgreSQL connectivity and return application/database health."""
    application = _application_info()
    try:
        test_database_connection()
    except (SQLAlchemyError, OSError):
        logger.warning("Database health check failed", exc_info=True)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "degraded",
            "application": application,
            "database": {
                "status": "unhealthy",
                "backend": "postgresql",
                "connection_tested": True,
                "detail": "Database connection test failed.",
            },
        }
    return {
        "status": "healthy",
        "application": application,
        "database": {
            "status": "healthy",
            "backend": "postgresql",
            "connection_tested": True,
            "detail": "SELECT 1 succeeded.",
        },
    }


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness(response: Response) -> dict[str, object]:
    """Return comprehensive readiness (DB, storage, optional Redis) plus non-blocking LLM status."""
    application = _application_info()
    db_ok = True
    try:
        test_database_connection()
        db_check: dict[str, object] = {
            "status": "healthy",
            "backend": "postgresql",
            "connection_tested": True,
            "detail": "SELECT 1 succeeded.",
        }
    except (SQLAlchemyError, OSError):
        db_ok = False
        logger.warning("Database readiness check failed", exc_info=True)
        db_check = {
            "status": "unhealthy",
            "backend": "postgresql",
            "connection_tested": True,
            "detail": "Database connection test failed.",
        }

    storage_ok, storage_check = _check_storage_ready()
    redis_check = auth_rate_limiter.check_health()
    redis_required = bool(settings.redis_url) or settings.rate_limit_backend == "redis"
    redis_ok = (not redis_required) or (redis_check.get("status") == "healthy")

    try:
        llm_status = get_llm_provider().check_health()
        llm_check = {
            "status": llm_status.status,
            "provider": llm_status.provider,
            "model": llm_status.configured_model,
            "model_available": llm_status.model_available,
            "available_models": llm_status.available_models,
            "detail": llm_status.detail,
        }
    except Exception:
        logger.warning("Ollama readiness check encountered an error", exc_info=True)
        llm_check = {
            "status": "unavailable",
            "provider": "ollama",
            "model": settings.ollama_model,
            "model_available": False,
            "available_models": [],
            "detail": "Ollama status check failed.",
        }

    overall_ready = db_ok and storage_ok and redis_ok
    if not overall_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "ready" if overall_ready else "not_ready",
        "application": application,
        "checks": {
            "database": db_check,
            "storage": storage_check,
            "redis": redis_check,
            "llm": llm_check,
        },
    }


@router.get("/health/llm", response_model=LLMHealthResponse)
def llm_health(response: Response) -> dict[str, object]:
    """Check Ollama availability and configured Qwen3 model status."""
    application = _application_info()
    llm_status = get_llm_provider().check_health()
    healthy = llm_status.status == "healthy"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {
        "status": "healthy" if healthy else "degraded",
        "application": application,
        "llm": {
            "status": llm_status.status,
            "provider": llm_status.provider,
            "model": llm_status.configured_model,
            "model_available": llm_status.model_available,
            "available_models": llm_status.available_models,
            "detail": llm_status.detail,
        },
    }
