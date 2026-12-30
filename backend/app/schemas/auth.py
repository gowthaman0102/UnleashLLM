"""Pydantic schemas for Phase 8 authentication, sessions, RBAC, and admin endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

AppRoleName = Literal[
    "administrator",
    "project_owner",
    "reviewer",
    "stakeholder",
]
ProjectMemberRoleName = Literal[
    "project_owner",
    "reviewer",
    "stakeholder",
]


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or "@" not in cleaned or len(cleaned) > 320:
        raise ValueError("A valid email address is required.")
    local, _, domain = cleaned.partition("@")
    if (
        not local
        or not domain
        or "." not in domain
        or any(ch.isspace() for ch in cleaned)
    ):
        raise ValueError("A valid email address is required.")
    return cleaned


class RegisterRequest(BaseModel):
    """Public account registration payload (strictly defaults to lowest-privilege role)."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=5, max_length=320)
    full_name: str = Field(..., min_length=2, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("full_name")
    @classmethod
    def check_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned


class LoginRequest(BaseModel):
    """Credential sign-in payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=5, max_length=320)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _normalize_email(value)


class ProfileUpdateRequest(BaseModel):
    """Authenticated self-profile update payload."""

    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(..., min_length=2, max_length=255)

    @field_validator("full_name")
    @classmethod
    def check_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 characters.")
        return cleaned


class ChangePasswordRequest(BaseModel):
    """Authenticated password update payload."""

    model_config = ConfigDict(extra="forbid")

    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    """Public forgot-password initiation payload."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(..., min_length=5, max_length=320)

    @field_validator("email")
    @classmethod
    def check_email(cls, value: str) -> str:
        return _normalize_email(value)


class ForgotPasswordResponse(BaseModel):
    """Non-enumerating response for password reset requests."""

    message: str
    expires_in_minutes: int


class ResetPasswordRequest(BaseModel):
    """Single-use password reset completion payload."""

    model_config = ConfigDict(extra="forbid")

    token: str = Field(..., min_length=16, max_length=512)
    new_password: str = Field(..., min_length=8, max_length=128)


class UserPublicResponse(BaseModel):
    """Sanitized user profile with resolved roles and effective permission codes."""

    id: UUID
    email: str
    full_name: str
    role: str
    roles: list[str]
    permissions: list[str]
    is_active: bool
    last_login_at: datetime | None
    password_changed_at: datetime | None
    locked_until: datetime | None
    failed_login_attempts: int
    created_at: datetime


class AuthSessionResponse(BaseModel):
    """Response returned on successful login or token refresh (cookies carry JWTs)."""

    user: UserPublicResponse
    token_type: Literal["cookie"] = "cookie"
    expires_in: int
    session_id: UUID
    csrf_token: str


class SessionResponse(BaseModel):
    """Active or historical refresh-token session metadata (no secret hashes)."""

    id: UUID
    user_id: UUID
    token_family_id: UUID
    user_agent: str | None
    created_at: datetime
    last_used_at: datetime | None
    expires_at: datetime
    revoked_at: datetime | None
    revocation_reason: str | None
    is_current: bool = False
    is_active: bool


class PermissionResponse(BaseModel):
    """RBAC permission definition."""

    id: UUID
    code: str
    resource: str
    action: str
    description: str


class RoleResponse(BaseModel):
    """RBAC role definition with attached permissions."""

    id: UUID
    name: str
    display_name: str
    description: str
    is_system: bool
    permissions: list[str]


class UserRoleUpdateRequest(BaseModel):
    """Administrator request replacing global roles assigned to a user."""

    model_config = ConfigDict(extra="forbid")

    roles: list[AppRoleName] = Field(..., min_length=1)


class AdminUserStatusUpdateRequest(BaseModel):
    """Administrator activation/deactivation payload."""

    model_config = ConfigDict(extra="forbid")

    is_active: bool
    reason: str | None = Field(default=None, max_length=255)


class AdminPasswordResetIssueResponse(BaseModel):
    """Explicit single-use reset token issued by an administrator for out-of-band delivery."""

    user_id: UUID
    email: str
    reset_token: str
    expires_at: datetime


class ProjectMemberCreateRequest(BaseModel):
    """Assign or update a user's project membership."""

    model_config = ConfigDict(extra="forbid")

    user_id: UUID | None = None
    email: str | None = Field(default=None, min_length=5, max_length=320)
    project_role: ProjectMemberRoleName

    @field_validator("email")
    @classmethod
    def normalize_optional_email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _normalize_email(value)


class ProjectMemberResponse(BaseModel):
    """Project-scoped membership record."""

    id: UUID
    project_id: UUID
    user_id: UUID
    user_email: str
    user_full_name: str
    user_global_role: str
    project_role: str
    granted_by_id: UUID | None
    created_at: datetime


class AuthAuditEventResponse(BaseModel):
    """Immutable authentication or authorization audit event entry."""

    id: UUID
    user_id: UUID | None
    actor_id: UUID | None
    event_type: str
    outcome: str
    target_email: str | None
    user_agent: str | None
    details: dict[str, object]
    created_at: datetime
