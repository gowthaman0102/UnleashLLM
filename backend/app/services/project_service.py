"""Project database operations."""

from collections.abc import Sequence
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.rbac import ROLE_PROJECT_OWNER
from app.models.auth import ProjectMembership
from app.models.project import Project
from app.models.report import Report
from app.schemas.project import ProjectCreate, ProjectStatus, ProjectUpdate
from app.services.report_storage_service import cleanup_report_artifacts


def create_project(
    db: Session,
    data: ProjectCreate,
    *,
    created_by_id: UUID | None = None,
) -> Project:
    """Create and persist a project, granting initial owner membership when user-owned."""
    payload = data.model_dump()
    if created_by_id is not None:
        payload["created_by_id"] = created_by_id
    project = Project(**payload)
    db.add(project)
    db.flush()
    if created_by_id is not None:
        db.add(
            ProjectMembership(
                project_id=project.id,
                user_id=created_by_id,
                project_role=ROLE_PROJECT_OWNER,
                granted_by_id=created_by_id,
            )
        )
    db.commit()
    db.refresh(project)
    return project


def list_projects(
    db: Session,
    search: str | None = None,
    status_filter: ProjectStatus | None = None,
    *,
    allowed_project_ids: Sequence[UUID] | None = None,
) -> Sequence[Project]:
    """List projects scoped to allowed_project_ids with optional search and status filtering."""
    statement = select(Project).order_by(Project.created_at.desc())
    if allowed_project_ids is not None:
        if not allowed_project_ids:
            return []
        statement = statement.where(Project.id.in_(list(allowed_project_ids)))
    if search:
        pattern = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Project.name.ilike(pattern),
                Project.project_type.ilike(pattern),
                Project.proponent.ilike(pattern),
                Project.location.ilike(pattern),
                Project.state.ilike(pattern),
                Project.district.ilike(pattern),
            )
        )
    if status_filter is not None:
        statement = statement.where(Project.status == status_filter.value)
    return db.execute(statement).scalars().all()


def get_project(db: Session, project_id: UUID) -> Project:
    """Return a project or raise a 404 error."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project not found.",
        )
    return project


def update_project(db: Session, project_id: UUID, data: ProjectUpdate) -> Project:
    """Apply a partial project update."""
    project = get_project(db, project_id)
    values = data.model_dump(exclude_unset=True)
    if "status" in values and values["status"] is not None:
        values["status"] = values["status"].value
    for field, value in values.items():
        setattr(project, field, value)
    if (project.latitude is None) != (project.longitude is None):
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Latitude and longitude must both be provided together or both cleared.",
        )
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, project_id: UUID) -> None:
    """Delete a project, rely on DB cascade, and remove associated report files cleanly."""
    project = get_project(db, project_id)
    report_ids = list(
        db.scalars(select(Report.id).where(Report.project_id == project_id)).all()
    )
    db.delete(project)
    db.commit()
    for rid in report_ids:
        cleanup_report_artifacts(rid)
