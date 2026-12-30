"""Application and database health endpoints."""

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy.exc import SQLAlchemyError

from app.ai.ollama_client import get_llm_provider
from app.core.config import settings
from app.db.session import test_database_connection
from app.schemas.health import LLMHealthResponse

router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/health/live")
def live() -> dict[str, object]:
    """Return application liveness without requiring database access."""
    return {
        "status": "ok",
        "application": {
            "name": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
        },
    }


@router.get("/health")
def health(response: Response) -> dict[str, object]:
    """Test PostgreSQL connectivity and return application/database health."""
    application = {
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }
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


@router.get("/health/llm", response_model=LLMHealthResponse)
def llm_health(response: Response) -> dict[str, object]:
    """Check local Ollama availability and configured Qwen3 model status."""
    application = {
        "name": settings.app_name,
        "version": settings.app_version,
        "environment": settings.app_env,
    }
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
