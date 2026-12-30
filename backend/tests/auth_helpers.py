"""Real PostgreSQL-backed authentication helpers for Phase 1-8 integration tests."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rbac import ROLE_ADMINISTRATOR, ROLE_PROJECT_OWNER
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    hash_token,
)
from app.models.auth import AuthAuditEvent, ProjectMembership, UserRole, UserSession
from app.models.user import User
from app.services.auth_service import ensure_rbac_catalog


@dataclass
class TestAuthUser:
    """Created synthetic user and real JWT session credentials for integration tests."""

    user_id: UUID
    email: str
    role: str
    session_id: UUID
    headers: dict[str, str]

    def cleanup(self, db: Session) -> None:
        """Delete synthetic user, sessions, roles, memberships, and audit rows."""
        db.query(AuthAuditEvent).filter(
            (AuthAuditEvent.user_id == self.user_id)
            | (AuthAuditEvent.actor_id == self.user_id)
            | (AuthAuditEvent.target_email == self.email)
        ).delete(synchronize_session=False)
        user = db.get(User, self.user_id)
        if user is not None:
            db.delete(user)
        db.commit()


def create_test_auth_user(
    db: Session,
    *,
    role: str = ROLE_ADMINISTRATOR,
    project_ids: list[UUID] | None = None,
    project_role: str | None = None,
    email: str | None = None,
    password: str = "TerraTest!2026Auth",
) -> TestAuthUser:
    """Persist an active user, RBAC role link, optional project memberships, and valid session."""
    roles_map = ensure_rbac_catalog(db)
    resolved_email = email or f"test-{uuid4().hex[:10]}@terratrace.test"
    user = User(
        email=resolved_email,
        password_hash=hash_password(password),
        full_name=f"Synthetic {role} User",
        role=role,
        is_active=True,
        token_version=1,
    )
    db.add(user)
    db.flush()

    db.add(
        UserRole(
            user_id=user.id,
            role_id=roles_map[role].id,
            assigned_by_id=user.id,
        )
    )
    if project_ids:
        effective_proj_role = project_role or (
            ROLE_PROJECT_OWNER if role == ROLE_ADMINISTRATOR else role
        )
        for pid in project_ids:
            existing = db.scalar(
                select(ProjectMembership).where(
                    ProjectMembership.project_id == pid,
                    ProjectMembership.user_id == user.id,
                )
            )
            if existing is None:
                db.add(
                    ProjectMembership(
                        project_id=pid,
                        user_id=user.id,
                        project_role=effective_proj_role,
                        granted_by_id=user.id,
                    )
                )

    session_id = uuid4()
    family_id = uuid4()
    refresh_jwt, refresh_exp = create_refresh_token(
        user_id=user.id,
        session_id=session_id,
        family_id=family_id,
    )
    access_jwt, _ = create_access_token(
        user_id=user.id,
        session_id=session_id,
        token_version=1,
        roles=[role],
        expires_delta=timedelta(minutes=30),
    )
    db.add(
        UserSession(
            id=session_id,
            user_id=user.id,
            token_family_id=family_id,
            refresh_token_hash=hash_token(refresh_jwt),
            expires_at=refresh_exp,
            last_used_at=datetime.now(UTC),
        )
    )
    db.commit()

    return TestAuthUser(
        user_id=user.id,
        email=resolved_email,
        role=role,
        session_id=session_id,
        headers={"Authorization": f"Bearer {access_jwt}"},
    )
