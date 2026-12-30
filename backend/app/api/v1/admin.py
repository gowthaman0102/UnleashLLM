"""Administrator RBAC management, user administration, session revocation, and audit routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.db.session import get_db
from app.schemas.auth import (
    AdminPasswordResetIssueResponse,
    AdminUserStatusUpdateRequest,
    AuthAuditEventResponse,
    PermissionResponse,
    RoleResponse,
    SessionResponse,
    UserPublicResponse,
    UserRoleUpdateRequest,
)
from app.services.admin_service import (
    get_admin_user_detail,
    issue_admin_password_reset,
    list_admin_sessions,
    list_admin_users,
    list_auth_audit_events,
    list_permissions_catalog,
    list_roles_catalog,
    update_user_roles,
    update_user_status,
)
from app.services.auth_service import revoke_session_by_id

router = APIRouter(prefix="/admin", tags=["administration"])


@router.get("/users", response_model=list[UserPublicResponse])
def admin_list_users(
    search: str | None = Query(default=None),
    role: str | None = Query(default=None),
    is_active: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(require_permission("users:read")),
    db: Session = Depends(get_db),
) -> list[UserPublicResponse]:
    """List platform users with search, role, and active-status filters."""
    return list_admin_users(
        db,
        search=search,
        role=role,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get("/users/{user_id}", response_model=UserPublicResponse)
def admin_get_user(
    user_id: UUID,
    _auth: AuthContext = Depends(require_permission("users:read")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Inspect a user's roles, permissions, and account lock metadata."""
    return get_admin_user_detail(db, user_id)


@router.put("/users/{user_id}/roles", response_model=UserPublicResponse)
def admin_assign_roles(
    user_id: UUID,
    data: UserRoleUpdateRequest,
    auth: AuthContext = Depends(require_permission("roles:manage")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Replace global RBAC roles for a user account."""
    return update_user_roles(
        db,
        target_user_id=user_id,
        data=data,
        acting_user=auth.user,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.patch("/users/{user_id}/status", response_model=UserPublicResponse)
def admin_set_user_status(
    user_id: UUID,
    data: AdminUserStatusUpdateRequest,
    auth: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Activate, unlock, or deactivate a user account safely."""
    return update_user_status(
        db,
        target_user_id=user_id,
        data=data,
        acting_user=auth.user,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.post(
    "/users/{user_id}/password-reset-token",
    response_model=AdminPasswordResetIssueResponse,
    status_code=status.HTTP_201_CREATED,
)
def admin_issue_password_reset(
    user_id: UUID,
    auth: AuthContext = Depends(require_permission("users:manage")),
    db: Session = Depends(get_db),
) -> AdminPasswordResetIssueResponse:
    """Issue a single-use reset token for administrator-assisted account recovery."""
    return issue_admin_password_reset(
        db,
        target_user_id=user_id,
        acting_user=auth.user,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.get("/roles", response_model=list[RoleResponse])
def admin_list_roles(
    _auth: AuthContext = Depends(require_permission("roles:read")),
    db: Session = Depends(get_db),
) -> list[RoleResponse]:
    """List system RBAC roles and assigned permission codes."""
    return list_roles_catalog(db)


@router.get("/permissions", response_model=list[PermissionResponse])
def admin_list_permissions(
    _auth: AuthContext = Depends(require_permission("roles:read")),
    db: Session = Depends(get_db),
) -> list[PermissionResponse]:
    """List all granular permission definitions."""
    return list_permissions_catalog(db)


@router.get("/sessions", response_model=list[SessionResponse])
def admin_list_sessions(
    user_id: UUID | None = Query(default=None),
    active_only: bool = Query(default=True),
    limit: int = Query(default=100, ge=1, le=200),
    _auth: AuthContext = Depends(require_permission("sessions:manage")),
    db: Session = Depends(get_db),
) -> list[SessionResponse]:
    """List active or historical refresh sessions across users."""
    return list_admin_sessions(
        db, user_id=user_id, active_only=active_only, limit=limit
    )


@router.post("/sessions/{session_id}/revoke", response_model=SessionResponse)
def admin_revoke_session(
    session_id: UUID,
    auth: AuthContext = Depends(require_permission("sessions:manage")),
    db: Session = Depends(get_db),
) -> SessionResponse:
    """Revoke any user session immediately."""
    return revoke_session_by_id(
        db,
        session_id=session_id,
        acting_user=auth.user,
        allow_any_user=True,
        reason="admin_revoked",
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.get("/audit-events", response_model=list[AuthAuditEventResponse])
def admin_list_audit_events(
    user_id: UUID | None = Query(default=None),
    event_type: str | None = Query(default=None),
    outcome: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> list[AuthAuditEventResponse]:
    """Retrieve immutable security and authentication audit events."""
    return list_auth_audit_events(
        db,
        user_id=user_id,
        event_type=event_type,
        outcome=outcome,
        limit=limit,
        offset=offset,
    )
