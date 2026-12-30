"""Authentication, profile, password-reset, and user-session API routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import (
    AuthContext,
    extract_request_metadata,
    get_current_auth,
    verify_csrf_for_cookie_auth,
)
from app.core.config import settings
from app.core.rate_limiter import auth_rate_limiter
from app.core.security import decode_jwt_token, hash_client_ip
from app.db.session import get_db
from app.schemas.auth import (
    AuthSessionResponse,
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    SessionResponse,
    UserPublicResponse,
)
from app.services.auth_service import (
    change_user_password,
    list_user_sessions,
    login_user,
    logout_session,
    register_user,
    request_password_reset,
    reset_password_with_token,
    revoke_session_by_id,
    rotate_refresh_session,
    to_user_public_response,
    update_own_profile,
)

router = APIRouter(prefix="/auth", tags=["authentication"])


def _rate_key(scope: str, client_ip: str | None, identifier: str | None = None) -> str:
    ip_part = hash_client_ip(client_ip) or "unknown"
    id_part = identifier.strip().lower() if identifier else ""
    return f"{scope}:{ip_part}:{id_part}"


@router.post(
    "/register",
    response_model=UserPublicResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    data: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Register a new stakeholder account with Argon2id password hashing."""
    client_ip, user_agent = extract_request_metadata(request)
    auth_rate_limiter.check_and_record(_rate_key("register", client_ip))
    return register_user(db, data, client_ip=client_ip, user_agent=user_agent)


@router.post("/login", response_model=AuthSessionResponse)
def login(
    data: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Verify credentials and set HTTP-only SameSite session cookies + CSRF token."""
    client_ip, user_agent = extract_request_metadata(request)
    auth_rate_limiter.check_and_record(_rate_key("login_ip", client_ip))
    auth_rate_limiter.check_and_record(_rate_key("login", client_ip, data.email))
    return login_user(db, data, response, client_ip=client_ip, user_agent=user_agent)


@router.post("/refresh", response_model=AuthSessionResponse)
def refresh_tokens(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Rotate refresh cookie and issue a fresh short-lived access session."""
    client_ip, user_agent = extract_request_metadata(request)
    auth_rate_limiter.check_and_record(_rate_key("refresh", client_ip))
    verify_csrf_for_cookie_auth(request)
    raw_refresh = request.cookies.get(settings.refresh_cookie_name)
    return rotate_refresh_session(
        db,
        raw_refresh_token=raw_refresh,
        response=response,
        client_ip=client_ip,
        user_agent=user_agent,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    """Revoke current session and clear auth cookies cleanly."""
    client_ip, user_agent = extract_request_metadata(request)
    access_cookie = request.cookies.get(settings.access_cookie_name)
    refresh_cookie = request.cookies.get(settings.refresh_cookie_name)
    bearer = request.headers.get("Authorization")
    session_id: UUID | None = None

    if access_cookie and not bearer:
        verify_csrf_for_cookie_auth(request)
    elif refresh_cookie and not bearer:
        verify_csrf_for_cookie_auth(request)

    token_to_inspect = (
        bearer.split(" ", 1)[1].strip() if bearer and " " in bearer else access_cookie
    )
    if token_to_inspect:
        try:
            payload = decode_jwt_token(token_to_inspect, expected_type="access")
            session_id = UUID(str(payload["sid"]))
        except Exception:
            session_id = None

    logout_session(
        db,
        response=response,
        session_id=session_id,
        raw_refresh_token=refresh_cookie,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=UserPublicResponse)
def get_me(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Return authenticated user's profile, roles, and resolved permissions."""
    return to_user_public_response(db, auth.user)


@router.patch("/me", response_model=UserPublicResponse)
def patch_me(
    data: ProfileUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> UserPublicResponse:
    """Update authenticated user's full name."""
    return update_own_profile(
        db,
        auth.user,
        data,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.post("/change-password", response_model=AuthSessionResponse)
def change_password(
    data: ChangePasswordRequest,
    response: Response,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    """Change current user password, revoke old tokens, and establish a fresh session."""
    return change_user_password(
        db,
        auth.user,
        data,
        response,
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def forgot_password(
    data: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ForgotPasswordResponse:
    """Initiate a single-use password reset without leaking account existence."""
    client_ip, user_agent = extract_request_metadata(request)
    auth_rate_limiter.check_and_record(
        _rate_key("forgot_password", client_ip, data.email)
    )
    return request_password_reset(db, data, client_ip=client_ip, user_agent=user_agent)


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(
    data: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> Response:
    """Complete a single-use password reset and revoke all existing user sessions."""
    client_ip, user_agent = extract_request_metadata(request)
    auth_rate_limiter.check_and_record(_rate_key("reset_password", client_ip))
    reset_password_with_token(db, data, client_ip=client_ip, user_agent=user_agent)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/sessions", response_model=list[SessionResponse])
def my_sessions(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> list[SessionResponse]:
    """List current user's active and historical sessions."""
    return list_user_sessions(
        db, user_id=auth.user.id, current_session_id=auth.session_id
    )


@router.post("/sessions/{session_id}/revoke", response_model=SessionResponse)
def revoke_my_session(
    session_id: UUID,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> SessionResponse:
    """Revoke one of the current user's sessions."""
    return revoke_session_by_id(
        db,
        session_id=session_id,
        acting_user=auth.user,
        allow_any_user=False,
        reason="user_revoked",
        client_ip=auth.client_ip,
        user_agent=auth.user_agent,
    )
