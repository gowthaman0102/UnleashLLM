"""Administration and project-membership authorization management services."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, selectinload

from app.core.rbac import (
    PROJECT_MEMBER_ROLES,
    ROLE_ADMINISTRATOR,
    ROLE_PRIORITY,
    ROLE_PROJECT_OWNER,
    ROLE_REVIEWER,
    highest_priority_role,
)
from app.models.auth import (
    AuthAuditEvent,
    Permission,
    ProjectMembership,
    Role,
    RolePermission,
    UserRole,
    UserSession,
)
from app.models.project import Project
from app.models.user import User
from app.schemas.auth import (
    AdminPasswordResetIssueResponse,
    AdminUserStatusUpdateRequest,
    AuthAuditEventResponse,
    PermissionResponse,
    ProjectMemberCreateRequest,
    ProjectMemberResponse,
    RoleResponse,
    SessionResponse,
    UserPublicResponse,
    UserRoleUpdateRequest,
)
from app.services.auth_service import (
    create_password_reset_token_for_user,
    ensure_rbac_catalog,
    record_auth_event,
    resolve_user_roles_and_permissions,
    to_user_public_response,
)


def list_admin_users(
    db: Session,
    *,
    search: str | None = None,
    role: str | None = None,
    is_active: bool | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[UserPublicResponse]:
    """List users for authorized administrators with optional filtering."""
    stmt = select(User).order_by(User.created_at.desc())
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.email.ilike(pattern), User.full_name.ilike(pattern)))
    if is_active is not None:
        stmt = stmt.where(User.is_active.is_(is_active))
    if role:
        cleaned_role = role.strip()
        stmt = stmt.where(
            User.id.in_(
                select(UserRole.user_id)
                .join(Role, UserRole.role_id == Role.id)
                .where(Role.name == cleaned_role)
            )
        )
    rows = list(db.scalars(stmt.offset(offset).limit(min(max(limit, 1), 200))).all())
    return [to_user_public_response(db, row) for row in rows]


def get_admin_user_detail(db: Session, user_id: UUID) -> UserPublicResponse:
    """Return user detail for administrator inspection."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )
    return to_user_public_response(db, user)


def _count_other_active_admins(db: Session, *, exclude_user_id: UUID) -> int:
    stmt = (
        select(func.count(func.distinct(User.id)))
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .where(
            Role.name == ROLE_ADMINISTRATOR,
            User.is_active.is_(True),
            User.id != exclude_user_id,
        )
    )
    return int(db.scalar(stmt) or 0)


def update_user_roles(
    db: Session,
    *,
    target_user_id: UUID,
    data: UserRoleUpdateRequest,
    acting_user: User,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> UserPublicResponse:
    """Assign global RBAC roles safely while preserving at least one active administrator."""
    roles_by_name = ensure_rbac_catalog(db)
    user = db.get(User, target_user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    requested_roles = sorted(set(data.roles))
    current_roles, _ = resolve_user_roles_and_permissions(db, user)
    if (
        ROLE_ADMINISTRATOR in current_roles
        and ROLE_ADMINISTRATOR not in requested_roles
        and _count_other_active_admins(db, exclude_user_id=user.id) < 1
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot remove administrator role from the last active administrator.",
        )

    db.query(UserRole).filter(UserRole.user_id == user.id).delete()
    db.flush()
    for role_name in requested_roles:
        db.add(
            UserRole(
                user_id=user.id,
                role_id=roles_by_name[role_name].id,
                assigned_by_id=acting_user.id,
            )
        )
    user.role = highest_priority_role(requested_roles)
    # Bump token version so privilege changes apply immediately on next API call
    user.token_version += 1

    record_auth_event(
        db,
        event_type="auth.roles_updated",
        outcome="success",
        user_id=user.id,
        actor_id=acting_user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"previous_roles": current_roles, "new_roles": requested_roles},
    )
    db.commit()
    db.refresh(user)
    return to_user_public_response(db, user)


def update_user_status(
    db: Session,
    *,
    target_user_id: UUID,
    data: AdminUserStatusUpdateRequest,
    acting_user: User,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> UserPublicResponse:
    """Activate or deactivate a user account safely (revoking active sessions on deactivation)."""
    user = db.get(User, target_user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )

    current_roles, _ = resolve_user_roles_and_permissions(db, user)
    if not data.is_active and ROLE_ADMINISTRATOR in current_roles:
        if _count_other_active_admins(db, exclude_user_id=user.id) < 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot deactivate the last active administrator account.",
            )

    now = datetime.now(UTC)
    user.is_active = data.is_active
    if data.is_active:
        user.failed_login_attempts = 0
        user.locked_until = None
        event_type = "auth.account_activated"
    else:
        user.token_version += 1
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now, revocation_reason="account_deactivated")
        )
        event_type = "auth.account_deactivated"

    record_auth_event(
        db,
        event_type=event_type,
        outcome="success",
        user_id=user.id,
        actor_id=acting_user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"reason": data.reason} if data.reason else {},
    )
    db.commit()
    db.refresh(user)
    return to_user_public_response(db, user)


def issue_admin_password_reset(
    db: Session,
    *,
    target_user_id: UUID,
    acting_user: User,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> AdminPasswordResetIssueResponse:
    """Allow an authorized administrator to generate a single-use reset token for out-of-band delivery."""
    user = db.get(User, target_user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="User not found."
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Activate the account before issuing a password reset token.",
        )
    raw_token, expires_at = create_password_reset_token_for_user(
        db, user, issued_by_id=acting_user.id
    )
    record_auth_event(
        db,
        event_type="auth.admin_reset_token_issued",
        outcome="success",
        user_id=user.id,
        actor_id=acting_user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()
    return AdminPasswordResetIssueResponse(
        user_id=user.id,
        email=user.email,
        reset_token=raw_token,
        expires_at=expires_at,
    )


def list_roles_catalog(db: Session) -> list[RoleResponse]:
    """List RBAC roles sorted by privilege priority with their permissions."""
    ensure_rbac_catalog(db)
    rows = list(
        db.scalars(
            select(Role).options(
                selectinload(Role.role_permissions).selectinload(
                    RolePermission.permission
                )
            )
        ).all()
    )
    order = {name: idx for idx, name in enumerate(ROLE_PRIORITY)}
    rows.sort(key=lambda r: order.get(r.name, 999))
    return [
        RoleResponse(
            id=r.id,
            name=r.name,
            display_name=r.display_name,
            description=r.description,
            is_system=r.is_system,
            permissions=sorted(
                rp.permission.code
                for rp in r.role_permissions
                if rp.permission is not None
            ),
        )
        for r in rows
    ]


def list_permissions_catalog(db: Session) -> list[PermissionResponse]:
    """List all fine-grained permissions ordered by code."""
    ensure_rbac_catalog(db)
    rows = list(db.scalars(select(Permission).order_by(Permission.code.asc())).all())
    return [
        PermissionResponse(
            id=p.id,
            code=p.code,
            resource=p.resource,
            action=p.action,
            description=p.description,
        )
        for p in rows
    ]


def list_admin_sessions(
    db: Session,
    *,
    user_id: UUID | None = None,
    active_only: bool = True,
    limit: int = 100,
) -> list[SessionResponse]:
    """List platform sessions for administrative inspection/revocation."""
    now = datetime.now(UTC)
    stmt = select(UserSession).order_by(UserSession.created_at.desc())
    if user_id is not None:
        stmt = stmt.where(UserSession.user_id == user_id)
    if active_only:
        stmt = stmt.where(
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
        )
    rows = list(db.scalars(stmt.limit(min(max(limit, 1), 200))).all())
    return [
        SessionResponse(
            id=row.id,
            user_id=row.user_id,
            token_family_id=row.token_family_id,
            user_agent=row.user_agent,
            created_at=row.created_at,
            last_used_at=row.last_used_at,
            expires_at=row.expires_at,
            revoked_at=row.revoked_at,
            revocation_reason=row.revocation_reason,
            is_current=False,
            is_active=row.revoked_at is None and row.expires_at > now,
        )
        for row in rows
    ]


def list_auth_audit_events(
    db: Session,
    *,
    user_id: UUID | None = None,
    event_type: str | None = None,
    outcome: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[AuthAuditEventResponse]:
    """List security and authentication audit events newest first."""
    stmt = select(AuthAuditEvent).order_by(AuthAuditEvent.created_at.desc())
    if user_id is not None:
        stmt = stmt.where(
            or_(AuthAuditEvent.user_id == user_id, AuthAuditEvent.actor_id == user_id)
        )
    if event_type:
        stmt = stmt.where(AuthAuditEvent.event_type == event_type.strip())
    if outcome:
        stmt = stmt.where(AuthAuditEvent.outcome == outcome.strip())
    rows = list(db.scalars(stmt.offset(offset).limit(min(max(limit, 1), 200))).all())
    return [
        AuthAuditEventResponse(
            id=row.id,
            user_id=row.user_id,
            actor_id=row.actor_id,
            event_type=row.event_type,
            outcome=row.outcome,
            target_email=row.target_email,
            user_agent=row.user_agent,
            details=dict(row.details or {}),
            created_at=row.created_at,
        )
        for row in rows
    ]


def list_project_members(db: Session, project_id: UUID) -> list[ProjectMemberResponse]:
    """List all users holding explicit membership on a project."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )
    rows = list(
        db.scalars(
            select(ProjectMembership)
            .options(selectinload(ProjectMembership.user))
            .where(ProjectMembership.project_id == project_id)
            .order_by(ProjectMembership.created_at.asc())
        ).all()
    )
    return [
        ProjectMemberResponse(
            id=row.id,
            project_id=row.project_id,
            user_id=row.user_id,
            user_email=row.user.email,
            user_full_name=row.user.full_name,
            user_global_role=row.user.role,
            project_role=row.project_role,
            granted_by_id=row.granted_by_id,
            created_at=row.created_at,
        )
        for row in rows
        if row.user is not None
    ]


def upsert_project_member(
    db: Session,
    *,
    project_id: UUID,
    data: ProjectMemberCreateRequest,
    acting_user: User,
    caller_is_admin: bool,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> ProjectMemberResponse:
    """Assign or update a user's project-scoped role with anti-escalation checks."""
    if data.project_role not in PROJECT_MEMBER_ROLES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid project role.",
        )
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    target_user: User | None = None
    if data.user_id is not None:
        target_user = db.get(User, data.user_id)
    elif data.email is not None:
        target_user = db.scalar(select(User).where(User.email == data.email))
    else:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Either user_id or email is required.",
        )
    if target_user is None or not target_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target active user account not found.",
        )

    target_global_roles, _ = resolve_user_roles_and_permissions(db, target_user)
    # Non-administrators cannot escalate themselves or grant roles exceeding target user's global role
    if not caller_is_admin:
        if target_user.id == acting_user.id and data.project_role != ROLE_PROJECT_OWNER:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Project owners cannot reassign their own project role to reviewer or stakeholder.",
            )
        if (
            data.project_role == ROLE_REVIEWER
            and ROLE_REVIEWER not in target_global_roles
            and ROLE_ADMINISTRATOR not in target_global_roles
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only users holding global reviewer role can be granted project reviewer access.",
            )
        if (
            data.project_role == ROLE_PROJECT_OWNER
            and ROLE_PROJECT_OWNER not in target_global_roles
            and ROLE_ADMINISTRATOR not in target_global_roles
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only users holding global project_owner role can be granted project owner access.",
            )

    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == target_user.id,
        )
    )
    if membership is None:
        membership = ProjectMembership(
            project_id=project_id,
            user_id=target_user.id,
            project_role=data.project_role,
            granted_by_id=acting_user.id,
        )
        db.add(membership)
        db.flush()
    else:
        membership.project_role = data.project_role
        membership.granted_by_id = acting_user.id

    record_auth_event(
        db,
        event_type="auth.project_member_updated",
        outcome="success",
        user_id=target_user.id,
        actor_id=acting_user.id,
        target_email=target_user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={
            "project_id": str(project_id),
            "project_role": data.project_role,
        },
    )
    db.commit()
    db.refresh(membership)
    return ProjectMemberResponse(
        id=membership.id,
        project_id=membership.project_id,
        user_id=membership.user_id,
        user_email=target_user.email,
        user_full_name=target_user.full_name,
        user_global_role=target_user.role,
        project_role=membership.project_role,
        granted_by_id=membership.granted_by_id,
        created_at=membership.created_at,
    )


def remove_project_member(
    db: Session,
    *,
    project_id: UUID,
    target_user_id: UUID,
    acting_user: User,
    caller_is_admin: bool,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Remove a user's project membership unless it would leave a non-admin project ownerless."""
    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == target_user_id,
        )
    )
    if membership is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Project membership not found.",
        )

    if not caller_is_admin and membership.project_role == ROLE_PROJECT_OWNER:
        remaining_owners = int(
            db.scalar(
                select(func.count(ProjectMembership.id)).where(
                    ProjectMembership.project_id == project_id,
                    ProjectMembership.project_role == ROLE_PROJECT_OWNER,
                    ProjectMembership.user_id != target_user_id,
                )
            )
            or 0
        )
        if remaining_owners < 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot remove the last project owner without administrator override.",
            )

    db.delete(membership)
    record_auth_event(
        db,
        event_type="auth.project_member_removed",
        outcome="success",
        user_id=target_user_id,
        actor_id=acting_user.id,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"project_id": str(project_id)},
    )
    db.commit()
