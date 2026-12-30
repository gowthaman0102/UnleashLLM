"""API v1 router."""

from fastapi import APIRouter

from app.api.v1.accountability import router as accountability_router
from app.api.v1.admin import router as admin_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.auth import router as auth_router
from app.api.v1.commitments import router as commitments_router
from app.api.v1.documents import router as documents_router
from app.api.v1.evidence import router as evidence_router
from app.api.v1.geospatial import router as geospatial_router
from app.api.v1.health import router as health_router
from app.api.v1.projects import router as projects_router
from app.api.v1.reports import router as reports_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["health"])
api_router.include_router(auth_router)
api_router.include_router(admin_router)
api_router.include_router(projects_router)
api_router.include_router(documents_router)
api_router.include_router(commitments_router)
api_router.include_router(evidence_router)
api_router.include_router(accountability_router)
api_router.include_router(analytics_router)
api_router.include_router(geospatial_router)
api_router.include_router(reports_router)
