"""Project API routes."""

from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectStatus,
    ProjectUpdate,
)
from app.services.project_service import (
    create_project,
    delete_project,
    get_project,
    list_projects,
    update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create(data: ProjectCreate, db: Session = Depends(get_db)) -> ProjectResponse:
    """Create a project."""
    return ProjectResponse.model_validate(create_project(db, data))


@router.get("", response_model=list[ProjectResponse])
def list_all(
    search: str | None = Query(default=None),
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
) -> Sequence[ProjectResponse]:
    """List projects with optional search and status filtering."""
    projects = list_projects(db, search=search, status_filter=status_filter)
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
def retrieve(project_id: UUID, db: Session = Depends(get_db)) -> ProjectResponse:
    """Retrieve a project."""
    return ProjectResponse.model_validate(get_project(db, project_id))


@router.patch("/{project_id}", response_model=ProjectResponse)
def update(
    project_id: UUID,
    data: ProjectUpdate,
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Update a project."""
    return ProjectResponse.model_validate(update_project(db, project_id, data))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(project_id: UUID, db: Session = Depends(get_db)) -> Response:
    """Delete a project."""
    delete_project(db, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
