"""Project API routes and project-membership management."""

from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    authorize_project_action,
    get_accessible_project_ids,
    get_current_auth,
    require_permission,
)
from app.db.session import get_db
from app.schemas.auth import ProjectMemberCreateRequest, ProjectMemberResponse
from app.schemas.project import (
    ProjectCreate,
    ProjectResponse,
    ProjectStatus,
    ProjectUpdate,
)
from app.services.admin_service import (
    list_project_members,
    remove_project_member,
    upsert_project_member,
)
from app.services.project_service import (
    create_project,
    delete_project,
    list_projects,
    update_project,
)

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create(
    data: ProjectCreate,
    auth: AuthContext = Depends(require_permission("projects:create")),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Create a project and assign the creator initial project_owner membership."""
    return ProjectResponse.model_validate(
        create_project(db, data, created_by_id=auth.user.id)
    )


@router.get("", response_model=list[ProjectResponse])
def list_all(
    search: str | None = Query(default=None),
    status_filter: ProjectStatus | None = Query(default=None, alias="status"),
    auth: AuthContext = Depends(require_permission("projects:read")),
    db: Session = Depends(get_db),
) -> Sequence[ProjectResponse]:
    """List authorized projects with optional search and status filtering."""
    allowed_ids = get_accessible_project_ids(db, auth)
    projects = list_projects(
        db,
        search=search,
        status_filter=status_filter,
        allowed_project_ids=allowed_ids,
    )
    return [ProjectResponse.model_validate(project) for project in projects]


@router.get("/{project_id}", response_model=ProjectResponse)
def retrieve(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Retrieve an authorized project."""
    project, _ = authorize_project_action(db, auth, project_id, "projects:read")
    return ProjectResponse.model_validate(project)


@router.patch("/{project_id}", response_model=ProjectResponse)
def update(
    project_id: UUID,
    data: ProjectUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectResponse:
    """Update an authorized project."""
    authorize_project_action(db, auth, project_id, "projects:update")
    return ProjectResponse.model_validate(update_project(db, project_id, data))


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Delete an authorized project."""
    authorize_project_action(db, auth, project_id, "projects:delete")
    delete_project(db, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{project_id}/members", response_model=list[ProjectMemberResponse])
def get_members(
    project_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[ProjectMemberResponse]:
    """List explicit project members and roles."""
    authorize_project_action(db, auth, project_id, "projects:members_manage")
    return list_project_members(db, project_id)


@router.post(
    "/{project_id}/members",
    response_model=ProjectMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def assign_member(
    project_id: UUID,
    data: ProjectMemberCreateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> ProjectMemberResponse:
    """Grant or update a user's project-scoped role with anti-escalation validation."""
    authorize_project_action(db, auth, project_id, "projects:members_manage")
    return upsert_project_member(
        db,
        project_id=project_id,
        data=data,
        acting_user=auth.user,
        caller_is_admin=auth.is_admin,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.delete(
    "/{project_id}/members/{member_user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def revoke_member(
    project_id: UUID,
    member_user_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> Response:
    """Revoke a user's access to a project."""
    authorize_project_action(db, auth, project_id, "projects:members_manage")
    remove_project_member(
        db,
        project_id=project_id,
        target_user_id=member_user_id,
        acting_user=auth.user,
        caller_is_admin=auth.is_admin,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
