"""Core authentication, session rotation, password reset, and RBAC lookup services."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_DNS, UUID, uuid4, uuid5

from fastapi import HTTPException, Response, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.rbac import (
    PERMISSION_DEFINITIONS,
    ROLE_DEFINITIONS,
    ROLE_PERMISSION_MAP,
    ROLE_STAKEHOLDER,
    highest_priority_role,
    permissions_for_roles,
)
from app.core.security import (
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    decode_jwt_token,
    emit_password_reset_delivery,
    generate_opaque_token,
    hash_client_ip,
    hash_password,
    hash_token,
    password_needs_rehash,
    set_auth_cookies,
    validate_password_policy,
    verify_password,
)
from app.db.session import SessionLocal
from app.models.auth import (
    AuthAuditEvent,
    PasswordResetToken,
    Permission,
    Role,
    RolePermission,
    UserRole,
    UserSession,
)
from app.models.user import User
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


def _clean_user_agent(user_agent: str | None) -> str | None:
    if not user_agent:
        return None
    cleaned = "".join(ch for ch in user_agent if 32 <= ord(ch) < 127).strip()
    return cleaned[:255] if cleaned else None


def ensure_rbac_catalog(db: Session) -> dict[str, Role]:
    """Ensure canonical system roles and permissions exist cleanly in PostgreSQL."""
    roles_by_name = {role.name: role for role in db.scalars(select(Role)).all()}
    perms_by_code = {perm.code: perm for perm in db.scalars(select(Permission)).all()}

    changed = False
    for name, meta in ROLE_DEFINITIONS.items():
        if name not in roles_by_name:
            role = Role(
                id=uuid5(NAMESPACE_DNS, f"terratrace.role.{name}"),
                name=name,
                display_name=meta["display_name"],
                description=meta["description"],
                is_system=True,
            )
            db.add(role)
            roles_by_name[name] = role
            changed = True

    for code, (resource, action, desc) in PERMISSION_DEFINITIONS.items():
        if code not in perms_by_code:
            perm = Permission(
                id=uuid5(NAMESPACE_DNS, f"terratrace.perm.{code}"),
                code=code,
                resource=resource,
                action=action,
                description=desc,
            )
            db.add(perm)
            perms_by_code[code] = perm
            changed = True

    if changed:
        db.flush()

    existing_links = {
        (rp.role_id, rp.permission_id)
        for rp in db.scalars(select(RolePermission)).all()
    }
    for role_name, perm_codes in ROLE_PERMISSION_MAP.items():
        role_id = roles_by_name[role_name].id
        for code in perm_codes:
            perm_id = perms_by_code[code].id
            if (role_id, perm_id) not in existing_links:
                db.add(
                    RolePermission(
                        id=uuid5(NAMESPACE_DNS, f"terratrace.rp.{role_name}:{code}"),
                        role_id=role_id,
                        permission_id=perm_id,
                    )
                )
                existing_links.add((role_id, perm_id))
                changed = True

    if changed:
        db.flush()
    return roles_by_name


def record_auth_event(
    db: Session,
    *,
    event_type: str,
    outcome: str,
    user_id: UUID | None = None,
    actor_id: UUID | None = None,
    target_email: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    """Append an immutable security audit event (never storing raw secrets or tokens)."""
    db.add(
        AuthAuditEvent(
            user_id=user_id,
            actor_id=actor_id,
            event_type=event_type,
            outcome=outcome,
            target_email=target_email,
            ip_address_hash=hash_client_ip(client_ip),
            user_agent=_clean_user_agent(user_agent),
            details=dict(details or {}),
        )
    )


def record_auth_event_isolated(
    *,
    event_type: str,
    outcome: str,
    user_id: UUID | None = None,
    actor_id: UUID | None = None,
    target_email: str | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
    details: dict[str, object] | None = None,
) -> None:
    """Persist an audit event in an independent transaction (survives HTTP 403 abort)."""
    try:
        with SessionLocal() as audit_db:
            record_auth_event(
                audit_db,
                event_type=event_type,
                outcome=outcome,
                user_id=user_id,
                actor_id=actor_id,
                target_email=target_email,
                client_ip=client_ip,
                user_agent=user_agent,
                details=details,
            )
            audit_db.commit()
    except Exception:
        pass


def resolve_user_roles_and_permissions(
    db: Session, user: User
) -> tuple[list[str], list[str]]:
    """Resolve user's effective RBAC roles and permission codes from database tables."""
    role_rows = list(
        db.scalars(
            select(Role)
            .join(UserRole, UserRole.role_id == Role.id)
            .where(UserRole.user_id == user.id)
            .options(
                selectinload(Role.role_permissions).selectinload(
                    RolePermission.permission
                )
            )
        ).all()
    )
    if role_rows:
        role_names = sorted({r.name for r in role_rows})
        perms: set[str] = set()
        for role_row in role_rows:
            for rp in role_row.role_permissions:
                if rp.permission is not None:
                    perms.add(rp.permission.code)
        # Fallback merge with canonical definitions if a custom/seeded link was sparse
        if not perms:
            perms = permissions_for_roles(role_names)
        return role_names, sorted(perms)

    fallback_role = user.role if user.role in ROLE_DEFINITIONS else ROLE_STAKEHOLDER
    return [fallback_role], sorted(permissions_for_roles({fallback_role}))


def to_user_public_response(db: Session, user: User) -> UserPublicResponse:
    """Build sanitized UserPublicResponse excluding password hashes and tokens."""
    roles, permissions = resolve_user_roles_and_permissions(db, user)
    primary = highest_priority_role(roles)
    return UserPublicResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=primary,
        roles=roles,
        permissions=permissions,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        password_changed_at=user.password_changed_at,
        locked_until=user.locked_until,
        failed_login_attempts=user.failed_login_attempts,
        created_at=user.created_at,
    )


def register_user(
    db: Session,
    data: RegisterRequest,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> UserPublicResponse:
    """Register a new account with the lowest-privilege stakeholder role."""
    validate_password_policy(data.password)
    roles_by_name = ensure_rbac_catalog(db)

    existing = db.scalar(select(User).where(User.email == data.email))
    if existing is not None:
        record_auth_event(
            db,
            event_type="auth.register_duplicate",
            outcome="failure",
            target_email=data.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    user = User(
        email=data.email,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role=ROLE_STAKEHOLDER,
        is_active=True,
        token_version=1,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        ) from exc

    db.add(
        UserRole(
            user_id=user.id,
            role_id=roles_by_name[ROLE_STAKEHOLDER].id,
            assigned_by_id=None,
        )
    )
    record_auth_event(
        db,
        event_type="auth.register",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"assigned_role": ROLE_STAKEHOLDER},
    )
    db.commit()
    db.refresh(user)
    return to_user_public_response(db, user)


def _issue_session_bundle(
    db: Session,
    *,
    user: User,
    response: Response,
    family_id: UUID | None = None,
    parent_session_id: UUID | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[AuthSessionResponse, UserSession]:
    session_id = uuid4()
    resolved_family = family_id or uuid4()
    refresh_token, refresh_exp = create_refresh_token(
        user_id=user.id,
        session_id=session_id,
        family_id=resolved_family,
    )
    roles, _ = resolve_user_roles_and_permissions(db, user)
    access_token, _access_exp = create_access_token(
        user_id=user.id,
        session_id=session_id,
        token_version=user.token_version,
        roles=roles,
    )
    csrf_token = generate_opaque_token(24)

    new_session = UserSession(
        id=session_id,
        user_id=user.id,
        token_family_id=resolved_family,
        refresh_token_hash=hash_token(refresh_token),
        parent_session_id=parent_session_id,
        expires_at=refresh_exp,
        last_used_at=datetime.now(UTC),
        ip_address_hash=hash_client_ip(client_ip),
        user_agent=_clean_user_agent(user_agent),
    )
    db.add(new_session)
    db.flush()

    set_auth_cookies(
        response,
        access_token=access_token,
        refresh_token=refresh_token,
        csrf_token=csrf_token,
    )
    payload = AuthSessionResponse(
        user=to_user_public_response(db, user),
        token_type="cookie",
        expires_in=settings.access_token_expire_minutes * 60,
        session_id=session_id,
        csrf_token=csrf_token,
    )
    return payload, new_session


def login_user(
    db: Session,
    data: LoginRequest,
    response: Response,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> AuthSessionResponse:
    """Authenticate credentials, enforce lockout protection, and issue session cookies."""
    now = datetime.now(UTC)
    user = db.scalar(select(User).where(User.email == data.email))

    if user is None:
        # Constant-work verify dummy hash to avoid timing side-channel user enumeration
        verify_password(
            data.password,
            "$argon2id$v=19$m=65536,t=3,p=4$dGVycmF0cmFjZQ$9q3N8q3N8q3N8q3N8q3N8q3N8q3N8q3N8q3N8q3N8q0",
        )
        record_auth_event(
            db,
            event_type="auth.login_failed",
            outcome="failure",
            target_email=data.email,
            client_ip=client_ip,
            user_agent=user_agent,
            details={"reason": "invalid_credentials"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if user.locked_until is not None and user.locked_until > now:
        record_auth_event(
            db,
            event_type="auth.login_blocked_locked",
            outcome="denied",
            user_id=user.id,
            target_email=user.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Account is temporarily locked due to repeated failed sign-in attempts.",
        )

    if not verify_password(data.password, user.password_hash):
        user.failed_login_attempts += 1
        locked_now = False
        if user.failed_login_attempts >= settings.max_failed_login_attempts:
            user.locked_until = now + timedelta(
                minutes=settings.account_lockout_minutes
            )
            locked_now = True
        record_auth_event(
            db,
            event_type="auth.account_locked" if locked_now else "auth.login_failed",
            outcome="failure",
            user_id=user.id,
            target_email=user.email,
            client_ip=client_ip,
            user_agent=user_agent,
            details={"failed_attempts": user.failed_login_attempts},
        )
        db.commit()
        if locked_now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Account is temporarily locked due to repeated failed sign-in attempts.",
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    if not user.is_active:
        record_auth_event(
            db,
            event_type="auth.login_failed",
            outcome="denied",
            user_id=user.id,
            target_email=user.email,
            client_ip=client_ip,
            user_agent=user_agent,
            details={"reason": "inactive_account"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact an administrator.",
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now

    session_response, session_row = _issue_session_bundle(
        db,
        user=user,
        response=response,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    record_auth_event(
        db,
        event_type="auth.login_success",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"session_id": str(session_row.id)},
    )
    db.commit()
    return session_response


def rotate_refresh_session(
    db: Session,
    *,
    raw_refresh_token: str | None,
    response: Response,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> AuthSessionResponse:
    """Validate and atomically rotate a refresh session; revoke family on reuse."""
    if not raw_refresh_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token missing.",
        )

    payload = decode_jwt_token(raw_refresh_token, expected_type="refresh")
    user_id = UUID(str(payload["sub"]))
    session_id = UUID(str(payload["sid"]))
    token_hash = hash_token(raw_refresh_token)
    now = datetime.now(UTC)

    session = db.scalar(select(UserSession).where(UserSession.id == session_id))
    if session is None or session.user_id != user_id:
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session not found or invalid.",
        )

    hash_matches = session.refresh_token_hash == token_hash
    if (
        not hash_matches
        or session.revoked_at is not None
        or session.replaced_by_session_id is not None
    ):
        # Reuse of a rotated/revoked refresh token -> revoke whole token family immediately
        db.execute(
            update(UserSession)
            .where(
                UserSession.token_family_id == session.token_family_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revocation_reason="refresh_token_reuse_detected")
        )
        user_row = db.get(User, user_id)
        if user_row is not None:
            user_row.token_version += 1
        record_auth_event(
            db,
            event_type="auth.refresh_reuse_detected",
            outcome="denied",
            user_id=user_id,
            target_email=user_row.email if user_row else None,
            client_ip=client_ip,
            user_agent=user_agent,
            details={"token_family_id": str(session.token_family_id)},
        )
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token reuse detected. Session family has been revoked.",
        )

    if session.expires_at <= now:
        session.revoked_at = now
        session.revocation_reason = "expired"
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh session has expired.",
        )

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        session.revoked_at = now
        session.revocation_reason = "account_inactive"
        db.commit()
        clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account is inactive.",
        )

    new_bundle, new_session = _issue_session_bundle(
        db,
        user=user,
        response=response,
        family_id=session.token_family_id,
        parent_session_id=session.id,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    session.revoked_at = now
    session.last_used_at = now
    session.revocation_reason = "rotated"
    session.replaced_by_session_id = new_session.id

    record_auth_event(
        db,
        event_type="auth.refresh_rotated",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={
            "previous_session_id": str(session.id),
            "new_session_id": str(new_session.id),
        },
    )
    db.commit()
    return new_bundle


def logout_session(
    db: Session,
    *,
    response: Response,
    session_id: UUID | None = None,
    raw_refresh_token: str | None = None,
    user: User | None = None,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Revoke active session and clear authentication cookies."""
    now = datetime.now(UTC)
    target_session: UserSession | None = None
    if session_id is not None:
        target_session = db.get(UserSession, session_id)
    elif raw_refresh_token:
        target_session = db.scalar(
            select(UserSession).where(
                UserSession.refresh_token_hash == hash_token(raw_refresh_token)
            )
        )

    if target_session is not None and target_session.revoked_at is None:
        target_session.revoked_at = now
        target_session.revocation_reason = "logout"

    effective_user_id = (
        user.id if user else (target_session.user_id if target_session else None)
    )
    record_auth_event(
        db,
        event_type="auth.logout",
        outcome="success",
        user_id=effective_user_id,
        actor_id=effective_user_id,
        target_email=user.email if user else None,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"session_id": str(target_session.id) if target_session else None},
    )
    db.commit()
    clear_auth_cookies(response)


def update_own_profile(
    db: Session,
    user: User,
    data: ProfileUpdateRequest,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> UserPublicResponse:
    """Update authenticated user's display name safely."""
    previous_name = user.full_name
    user.full_name = data.full_name
    record_auth_event(
        db,
        event_type="auth.profile_updated",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"previous_name": previous_name, "new_name": user.full_name},
    )
    db.commit()
    db.refresh(user)
    return to_user_public_response(db, user)


def change_user_password(
    db: Session,
    user: User,
    data: ChangePasswordRequest,
    response: Response,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> AuthSessionResponse:
    """Verify current password, rotate password hash, revoke prior sessions, and reissue session."""
    if not verify_password(data.current_password, user.password_hash):
        record_auth_event(
            db,
            event_type="auth.password_change_failed",
            outcome="failure",
            user_id=user.id,
            actor_id=user.id,
            target_email=user.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Current password is incorrect.",
        )

    validate_password_policy(data.new_password)
    if verify_password(data.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="New password must differ from current password.",
        )

    now = datetime.now(UTC)
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = now
    user.token_version += 1

    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason="password_changed")
    )

    bundle, session_row = _issue_session_bundle(
        db,
        user=user,
        response=response,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    record_auth_event(
        db,
        event_type="auth.password_changed",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
        details={"new_session_id": str(session_row.id)},
    )
    db.commit()
    return bundle


def create_password_reset_token_for_user(
    db: Session,
    user: User,
    *,
    issued_by_id: UUID | None = None,
) -> tuple[str, datetime]:
    """Generate and persist a hashed single-use password reset token."""
    now = datetime.now(UTC)
    expires_at = now + timedelta(minutes=settings.password_reset_token_expire_minutes)
    # Invalidate previously unused reset tokens for this user
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    raw_token = generate_opaque_token(32)
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(raw_token),
            issued_by_id=issued_by_id,
            expires_at=expires_at,
        )
    )
    db.flush()
    return raw_token, expires_at


def request_password_reset(
    db: Session,
    data: ForgotPasswordRequest,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> ForgotPasswordResponse:
    """Issue a reset token when an active account matches without disclosing existence."""
    user = db.scalar(select(User).where(User.email == data.email))
    raw_token: str | None = None
    expires_at: datetime | None = None
    if user is not None and user.is_active:
        raw_token, expires_at = create_password_reset_token_for_user(db, user)
        record_auth_event(
            db,
            event_type="auth.password_reset_requested",
            outcome="success",
            user_id=user.id,
            target_email=user.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    else:
        record_auth_event(
            db,
            event_type="auth.password_reset_requested",
            outcome="ignored",
            target_email=data.email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    db.commit()
    if raw_token is not None and expires_at is not None and user is not None:
        emit_password_reset_delivery(user.email, raw_token, expires_at)

    return ForgotPasswordResponse(
        message=(
            "If an active account matches that email address, password reset "
            "instructions have been issued."
        ),
        expires_in_minutes=settings.password_reset_token_expire_minutes,
    )


def reset_password_with_token(
    db: Session,
    data: ResetPasswordRequest,
    *,
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Complete single-use password reset, update password, and revoke all active sessions."""
    validate_password_policy(data.new_password)
    now = datetime.now(UTC)
    token_hash = hash_token(data.token)
    row = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    if row is None or row.used_at is not None or row.expires_at <= now:
        record_auth_event(
            db,
            event_type="auth.password_reset_failed",
            outcome="failure",
            user_id=row.user_id if row else None,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid, expired, or has already been used.",
        )

    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        row.used_at = now
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password reset token is invalid, expired, or has already been used.",
        )

    row.used_at = now
    db.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = now
    user.failed_login_attempts = 0
    user.locked_until = None
    user.token_version += 1

    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now, revocation_reason="password_reset")
    )
    record_auth_event(
        db,
        event_type="auth.password_reset_completed",
        outcome="success",
        user_id=user.id,
        actor_id=user.id,
        target_email=user.email,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()


def list_user_sessions(
    db: Session,
    *,
    user_id: UUID,
    current_session_id: UUID | None = None,
) -> list[SessionResponse]:
    """List user's active and recent historical sessions without token hashes."""
    now = datetime.now(UTC)
    rows = list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user_id)
            .order_by(UserSession.created_at.desc())
            .limit(50)
        ).all()
    )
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
            is_current=current_session_id is not None and row.id == current_session_id,
            is_active=row.revoked_at is None and row.expires_at > now,
        )
        for row in rows
    ]


def revoke_session_by_id(
    db: Session,
    *,
    session_id: UUID,
    acting_user: User,
    allow_any_user: bool = False,
    reason: str = "manual_revocation",
    client_ip: str | None = None,
    user_agent: str | None = None,
) -> SessionResponse:
    """Revoke a session owned by acting_user (or any user for administrators)."""
    row = db.get(UserSession, session_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Session not found."
        )
    if not allow_any_user and row.user_id != acting_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot revoke another user's session.",
        )

    now = datetime.now(UTC)
    if row.revoked_at is None:
        row.revoked_at = now
        row.revocation_reason = reason
        record_auth_event(
            db,
            event_type="auth.session_revoked",
            outcome="success",
            user_id=row.user_id,
            actor_id=acting_user.id,
            client_ip=client_ip,
            user_agent=user_agent,
            details={"session_id": str(row.id), "reason": reason},
        )
        db.commit()
        db.refresh(row)

    return SessionResponse(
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
