"""Phase 7 stakeholder accountability report generation and download API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_project_action,
    authorize_report_action,
    get_accessible_project_ids,
    get_current_auth,
    require_permission,
)
from app.core.rbac import ROLE_STAKEHOLDER
from app.db.session import get_db
from app.models.auth import ProjectMembership
from app.schemas.report import (
    ReportCreateRequest,
    ReportDetailResponse,
    ReportExportFormat,
    ReportLanguage,
    ReportRegenerateRequest,
    ReportResponse,
    ReportStatus,
    ReportStatusResponse,
    ReportType,
)
from app.services.report_job_manager import (
    create_and_enqueue_report,
    delete_report,
    get_report,
    list_reports,
    regenerate_report,
)
from app.services.report_storage_service import (
    build_safe_download_filename,
    resolve_download_artifact,
)

router = APIRouter(prefix="/reports", tags=["reports"])


def _stream_report_artifact(
    db: Session,
    auth: AuthContext,
    report_id: UUID,
    export_format: ReportExportFormat,
) -> FileResponse:
    report, _ = authorize_report_action(db, auth, report_id, "reports:download")
    if report.status != "completed":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Report is '{report.status}' and artifacts are not ready for download.",
        )

    filename_map = {
        "pdf": report.pdf_stored_filename,
        "csv": report.csv_stored_filename,
        "json": report.json_stored_filename,
    }
    stored_filename = filename_map.get(export_format)
    path, media_type = resolve_download_artifact(
        report.id, stored_filename, export_format
    )
    safe_name = build_safe_download_filename(
        report.report_type,
        report.version,
        report.language,
        export_format,
        report.id,
    )
    return FileResponse(
        path=path,
        media_type=media_type,
        filename=safe_name,
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@router.post(
    "",
    response_model=ReportResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_report_generation(
    data: ReportCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportResponse:
    """Enqueue asynchronous generation of a bilingual PDF/CSV/JSON accountability report."""
    if data.project_id is not None:
        authorize_project_action(db, auth, data.project_id, "reports:create")
    elif not auth.has_permission("reports:portfolio"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portfolio-wide reports require administrator privileges.",
        )
    report = create_and_enqueue_report(db, data)
    return ReportResponse.from_report(get_report(db, report.id))


@router.get("", response_model=list[ReportResponse])
def list_report_history(
    project_id: UUID | None = Query(default=None),
    report_type: ReportType | None = Query(default=None),
    status_filter: ReportStatus | None = Query(default=None, alias="status"),
    language: ReportLanguage | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    auth: AuthContext = Depends(require_permission("reports:read")),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    """List report generation history scoped strictly to authorized projects."""
    stakeholder_project_ids: list[UUID] | None = None
    if project_id is not None:
        _, project_role = authorize_project_action(db, auth, project_id, "reports:read")
        if project_role == ROLE_STAKEHOLDER:
            if status_filter is not None and status_filter != "completed":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Stakeholders may only access completed reports.",
                )
            status_filter = "completed"
    elif not auth.is_admin:
        stakeholder_project_ids = list(
            db.scalars(
                select(ProjectMembership.project_id).where(
                    ProjectMembership.user_id == auth.user.id,
                    ProjectMembership.project_role == ROLE_STAKEHOLDER,
                )
            ).all()
        )

    allowed_ids = get_accessible_project_ids(db, auth)
    items = list_reports(
        db,
        project_id=project_id,
        report_type=report_type,
        status_filter=status_filter,
        language=language,
        limit=limit,
        offset=offset,
        allowed_project_ids=allowed_ids,
        include_portfolio=auth.has_permission("reports:portfolio"),
        stakeholder_only_project_ids=stakeholder_project_ids,
    )
    return [ReportResponse.from_report(item) for item in items]


@router.get("/{report_id}", response_model=ReportDetailResponse)
def retrieve_report_detail(
    report_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportDetailResponse:
    """Retrieve full report metadata alongside the immutable verified snapshot."""
    authorize_report_action(db, auth, report_id, "reports:read")
    return ReportDetailResponse.from_report_detail(get_report(db, report_id))


@router.get("/{report_id}/status", response_model=ReportStatusResponse)
def retrieve_report_status(
    report_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportStatusResponse:
    """Retrieve lightweight generation progress and artifact availability flags."""
    authorize_report_action(db, auth, report_id, "reports:read")
    report = get_report(db, report_id)
    base = ReportResponse.from_report(report)
    return ReportStatusResponse(
        id=base.id,
        project_id=base.project_id,
        report_type=base.report_type,
        language=base.language,
        version=base.version,
        status=base.status,
        ai_summary_status=base.ai_summary_status,
        pdf_renderer_engine=base.pdf_renderer_engine,
        pdf_page_count=base.pdf_page_count,
        pdf_available=base.pdf_available,
        csv_available=base.csv_available,
        json_available=base.json_available,
        error=base.error,
        error_code=base.error_code,
        started_at=base.started_at,
        completed_at=base.completed_at,
    )


@router.post(
    "/{report_id}/regenerate",
    response_model=ReportResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def regenerate_report_version(
    report_id: UUID,
    data: ReportRegenerateRequest | None = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ReportResponse:
    """Generate a new versioned snapshot linked to an existing authorized report."""
    existing, _ = authorize_report_action(db, auth, report_id, "reports:create")
    if existing.project_id is None and not auth.has_permission("reports:portfolio"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portfolio-wide reports require administrator privileges.",
        )
    report = regenerate_report(db, report_id, data)
    return ReportResponse.from_report(get_report(db, report.id))


@router.get("/{report_id}/download/{export_format}")
def download_report_artifact(
    report_id: UUID,
    export_format: ReportExportFormat,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download stored PDF, CSV, or JSON report artifact securely."""
    return _stream_report_artifact(db, auth, report_id, export_format)


@router.get("/{report_id}/export/csv")
def export_report_csv(
    report_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download UTF-8 CSV dataset matching the immutable report snapshot."""
    return _stream_report_artifact(db, auth, report_id, "csv")


@router.get("/{report_id}/export/json")
def export_report_json(
    report_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> FileResponse:
    """Download machine-readable UTF-8 JSON matching the immutable report snapshot."""
    return _stream_report_artifact(db, auth, report_id, "json")


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_report(
    report_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Delete a completed or failed authorized report and clean up stored export artifacts."""
    existing, _ = authorize_report_action(db, auth, report_id, "reports:delete")
    if existing.project_id is None and not auth.has_permission("reports:portfolio"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portfolio-wide reports require administrator privileges.",
        )
    delete_report(db, report_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
