"""Application and database health endpoints."""

import logging

from fastapi import APIRouter, Response, status
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.db.session import test_database_connection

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
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Database health check failed", exc_info=True)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "degraded",
            "application": application,
            "database": {
                "status": "unhealthy",
                "backend": "postgresql",
                "connection_tested": True,
                "detail": str(exc),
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
