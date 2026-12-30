"""FastAPI authentication, CSRF, RBAC, and project-scoped authorization dependencies."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rbac import (
    ROLE_ADMINISTRATOR,
    ROLE_PERMISSION_MAP,
    ROLE_STAKEHOLDER,
)
from app.core.security import constant_time_equals, decode_jwt_token
from app.db.session import get_db
from app.models.accountability import CommitmentEvidenceMatch
from app.models.amendment import CommitmentAmendment
from app.models.auth import ProjectMembership, UserSession
from app.models.commitment import Commitment
from app.models.document import Document
from app.models.evidence import Evidence, EvidenceAssessment
from app.models.finding import Finding
from app.models.geospatial import GeospatialSite
from app.models.project import Project
from app.models.report import Report
from app.models.user import User
from app.services.auth_service import (
    record_auth_event_isolated,
    resolve_user_roles_and_permissions,
)

_STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass
class AuthContext:
    """Verified authentication and RBAC authorization context for the current request."""

    user: User
    session_id: UUID
    roles: set[str]
    permissions: set[str]
    auth_method: Literal["cookie", "bearer"]
    client_ip: str | None
    user_agent: str | None

    @property
    def is_admin(self) -> bool:
        return ROLE_ADMINISTRATOR in self.roles

    def has_permission(self, permission: str) -> bool:
        return permission in self.permissions


def extract_request_metadata(request: Request) -> tuple[str | None, str | None]:
    """Safely extract client IP and User-Agent without trusting spoofable secrets."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("User-Agent")
    return client_ip, user_agent


def verify_csrf_for_cookie_auth(request: Request) -> None:
    """Enforce double-submit CSRF token validation for state-changing cookie requests."""
    if request.method.upper() not in _STATE_CHANGING_METHODS:
        return
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    csrf_header = request.headers.get("X-CSRF-Token")
    if not constant_time_equals(csrf_cookie, csrf_header):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )


def _extract_bearer_token(request: Request) -> str | None:
    header = request.headers.get("Authorization")
    if not header:
        return None
    parts = header.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return parts[1].strip()


def get_current_auth(
    request: Request,
    db: Session = Depends(get_db),
) -> AuthContext:
    """Authenticate access token (cookie or Bearer), verify active session, and enforce CSRF."""
    client_ip, user_agent = extract_request_metadata(request)
    bearer_token = _extract_bearer_token(request)
    cookie_token = request.cookies.get(settings.access_cookie_name)

    if bearer_token is not None:
        raw_token = bearer_token
        auth_method: Literal["cookie", "bearer"] = "bearer"
    elif cookie_token:
        raw_token = cookie_token
        auth_method = "cookie"
    else:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if auth_method == "cookie":
        verify_csrf_for_cookie_auth(request)

    payload = decode_jwt_token(raw_token, expected_type="access")
    user_id = UUID(str(payload["sub"]))
    session_id = UUID(str(payload["sid"]))
    token_version = payload.get("tv")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive or missing.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if token_version != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has been invalidated.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    now = datetime.now(UTC)
    session = db.get(UserSession, session_id)
    if (
        session is None
        or session.user_id != user.id
        or session.revoked_at is not None
        or session.expires_at <= now
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is revoked or expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    roles_list, perms_list = resolve_user_roles_and_permissions(db, user)
    return AuthContext(
        user=user,
        session_id=session.id,
        roles=set(roles_list),
        permissions=set(perms_list),
        auth_method=auth_method,
        client_ip=client_ip,
        user_agent=user_agent,
    )


def get_current_user(auth: AuthContext = Depends(get_current_auth)) -> User:
    """Return authenticated User model."""
    return auth.user


def require_permission(permission: str) -> Callable[..., AuthContext]:
    """Dependency requiring a global RBAC permission code."""

    def _dependency(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if permission not in auth.permissions:
            record_auth_event_isolated(
                event_type="auth.unauthorized_access",
                outcome="denied",
                user_id=auth.user.id,
                actor_id=auth.user.id,
                target_email=auth.user.email,
                client_ip=auth.client_ip,
                user_agent=auth.user_agent,
                details={"required_permission": permission},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return auth

    return _dependency


def get_accessible_project_ids(db: Session, auth: AuthContext) -> list[UUID] | None:
    """Return None for administrators (all projects) or authorized project UUIDs for non-admins."""
    if auth.is_admin:
        return None
    return list(
        db.scalars(
            select(ProjectMembership.project_id).where(
                ProjectMembership.user_id == auth.user.id
            )
        ).all()
    )


def _deny_project_access(
    auth: AuthContext, project_id: UUID, reason: str, permission: str
) -> None:
    record_auth_event_isolated(
        event_type="auth.unauthorized_access",
        outcome="denied",
        user_id=auth.user.id,
        actor_id=auth.user.id,
        target_email=auth.user.email,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
        details={
            "project_id": str(project_id),
            "required_permission": permission,
            "reason": reason,
        },
    )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="You do not have permission to perform this action on the requested project.",
    )


def authorize_project_action(
    db: Session,
    auth: AuthContext,
    project_id: UUID,
    permission: str,
) -> tuple[Project, str]:
    """Verify project existence, membership isolation, and role permission."""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Project not found."
        )

    if auth.is_admin:
        return project, ROLE_ADMINISTRATOR

    membership = db.scalar(
        select(ProjectMembership).where(
            ProjectMembership.project_id == project_id,
            ProjectMembership.user_id == auth.user.id,
        )
    )
    if membership is None:
        _deny_project_access(auth, project_id, "not_project_member", permission)

    assert membership is not None
    project_role_perms = ROLE_PERMISSION_MAP.get(membership.project_role, frozenset())
    if permission not in project_role_perms or permission not in auth.permissions:
        _deny_project_access(auth, project_id, "insufficient_project_role", permission)

    return project, membership.project_role


def authorize_document_action(
    db: Session, auth: AuthContext, document_id: UUID, permission: str
) -> tuple[Document, str]:
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Document not found."
        )
    _, project_role = authorize_project_action(
        db, auth, document.project_id, permission
    )
    return document, project_role


def authorize_commitment_action(
    db: Session, auth: AuthContext, commitment_id: UUID, permission: str
) -> tuple[Commitment, str]:
    commitment = db.get(Commitment, commitment_id)
    if commitment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Commitment not found."
        )
    _, project_role = authorize_project_action(
        db, auth, commitment.project_id, permission
    )
    if project_role == ROLE_STAKEHOLDER and commitment.review_status != "approved":
        _deny_project_access(
            auth,
            commitment.project_id,
            "stakeholder_unapproved_commitment",
            permission,
        )
    return commitment, project_role


def authorize_evidence_action(
    db: Session, auth: AuthContext, evidence_id: UUID, permission: str
) -> tuple[Evidence, str]:
    evidence = db.get(Evidence, evidence_id)
    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Evidence item not found."
        )
    _, project_role = authorize_project_action(
        db, auth, evidence.project_id, permission
    )
    if project_role == ROLE_STAKEHOLDER and evidence.review_status != "approved":
        _deny_project_access(
            auth,
            evidence.project_id,
            "stakeholder_unapproved_evidence",
            permission,
        )
    return evidence, project_role


def authorize_assessment_action(
    db: Session, auth: AuthContext, assessment_id: UUID, permission: str
) -> tuple[EvidenceAssessment, str]:
    assessment = db.get(EvidenceAssessment, assessment_id)
    if assessment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence assessment not found.",
        )
    evidence = db.get(Evidence, assessment.evidence_id)
    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence item not found.",
        )
    _, project_role = authorize_project_action(
        db, auth, evidence.project_id, permission
    )
    return assessment, project_role


def authorize_match_action(
    db: Session, auth: AuthContext, match_id: UUID, permission: str
) -> tuple[CommitmentEvidenceMatch, str]:
    match = db.get(CommitmentEvidenceMatch, match_id)
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Commitment-evidence match not found.",
        )
    _, project_role = authorize_project_action(db, auth, match.project_id, permission)
    return match, project_role


def authorize_finding_action(
    db: Session, auth: AuthContext, finding_id: UUID, permission: str
) -> tuple[Finding, str]:
    finding = db.get(Finding, finding_id)
    if finding is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Finding not found."
        )
    _, project_role = authorize_project_action(db, auth, finding.project_id, permission)
    return finding, project_role


def authorize_amendment_action(
    db: Session, auth: AuthContext, amendment_id: UUID, permission: str
) -> tuple[CommitmentAmendment, str]:
    amendment = db.get(CommitmentAmendment, amendment_id)
    if amendment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Commitment amendment not found.",
        )
    _, project_role = authorize_project_action(
        db, auth, amendment.project_id, permission
    )
    return amendment, project_role


def authorize_geospatial_site_action(
    db: Session, auth: AuthContext, site_id: UUID, permission: str
) -> tuple[GeospatialSite, str]:
    site = db.get(GeospatialSite, site_id)
    if site is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Geospatial site not found."
        )
    _, project_role = authorize_project_action(db, auth, site.project_id, permission)
    return site, project_role


def authorize_report_action(
    db: Session, auth: AuthContext, report_id: UUID, permission: str
) -> tuple[Report, str]:
    report = db.get(Report, report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Report not found."
        )
    if report.project_id is None:
        if not auth.is_admin:
            record_auth_event_isolated(
                event_type="auth.unauthorized_access",
                outcome="denied",
                user_id=auth.user.id,
                actor_id=auth.user.id,
                target_email=auth.user.email,
                client_ip=auth.client_ip,
                user_agent=auth.user_agent,
                details={
                    "report_id": str(report_id),
                    "required_permission": permission,
                    "reason": "portfolio_report_admin_only",
                },
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Portfolio-wide reports are restricted to administrators.",
            )
        return report, ROLE_ADMINISTRATOR

    _, project_role = authorize_project_action(db, auth, report.project_id, permission)
    if project_role == ROLE_STAKEHOLDER and report.status != "completed":
        _deny_project_access(
            auth,
            report.project_id,
            "stakeholder_uncompleted_report",
            permission,
        )
    return report, project_role
