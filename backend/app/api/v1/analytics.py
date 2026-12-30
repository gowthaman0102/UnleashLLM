"""Phase 6 advanced analytics API routes."""

from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_project_action,
    get_accessible_project_ids,
    get_current_auth,
    require_permission,
)
from app.db.session import get_db
from app.schemas.analytics import PeriodGranularity, PortfolioAnalyticsResponse
from app.services.analytics_service import get_portfolio_analytics

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview", response_model=PortfolioAnalyticsResponse)
def get_analytics_overview(
    project_id: UUID | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    state: str | None = Query(default=None),
    category: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    granularity: PeriodGranularity = Query(default="month"),
    auth: AuthContext = Depends(require_permission("analytics:read")),
    db: Session = Depends(get_db),
) -> PortfolioAnalyticsResponse:
    """Return portfolio-wide or filtered environmental accountability analytics scoped to access."""
    if project_id is not None:
        authorize_project_action(db, auth, project_id, "analytics:read")
    allowed_ids = get_accessible_project_ids(db, auth)
    return get_portfolio_analytics(
        db,
        project_id=project_id,
        status_filter=status_filter,
        state=state,
        category=category,
        date_from=date_from,
        date_to=date_to,
        granularity=granularity,
        allowed_project_ids=allowed_ids,
    )


@router.get("/projects/{project_id}", response_model=PortfolioAnalyticsResponse)
def get_project_analytics(
    project_id: UUID,
    category: str | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    granularity: PeriodGranularity = Query(default="month"),
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> PortfolioAnalyticsResponse:
    """Return analytics scoped to a single authorized environmental project."""
    authorize_project_action(db, auth, project_id, "analytics:read")
    return get_portfolio_analytics(
        db,
        project_id=project_id,
        category=category,
        date_from=date_from,
        date_to=date_to,
        granularity=granularity,
    )
