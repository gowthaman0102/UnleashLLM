"""Cryptographic helpers, Argon2id password hashing, JWT validation, and auth cookies."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
import hashlib
import hmac
import secrets
from typing import Any
from uuid import UUID, uuid4

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import HTTPException, Response, status
import jwt
from jwt import InvalidTokenError

from app.core.config import settings

_PASSWORD_HASHER = PasswordHasher()

ResetDeliveryHook = Callable[[str, str, datetime], None]
_reset_delivery_hook: ResetDeliveryHook | None = None


def register_password_reset_delivery_hook(hook: ResetDeliveryHook | None) -> None:
    """Register or clear an in-process delivery hook for password reset tokens (used in tests/dev)."""
    global _reset_delivery_hook
    _reset_delivery_hook = hook


def emit_password_reset_delivery(
    email: str, raw_token: str, expires_at: datetime
) -> None:
    """Deliver a newly generated reset token via test hook or configured SMTP service."""
    if _reset_delivery_hook is not None:
        _reset_delivery_hook(email, raw_token, expires_at)
        return

    from app.services.email_service import deliver_password_reset_email

    deliver_password_reset_email(email, raw_token, expires_at)


def validate_password_policy(password: str, *, min_length: int | None = None) -> None:
    """Enforce password length and complexity without truncating or exposing input."""
    required_len = min_length or settings.password_min_length
    if len(password) < required_len:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Password must be at least {required_len} characters long.",
        )
    if len(password) > 128:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Password must be at most 128 characters long.",
        )
    if password.strip() == "":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Password cannot be blank.",
        )
    has_upper = any(ch.isupper() for ch in password)
    has_lower = any(ch.islower() for ch in password)
    has_digit = any(ch.isdigit() for ch in password)
    has_symbol = any(not ch.isalnum() and not ch.isspace() for ch in password)
    if not (has_upper and has_lower and has_digit and has_symbol):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                "Password must include at least one uppercase letter, one lowercase "
                "letter, one number, and one special character."
            ),
        )


def hash_password(password: str) -> str:
    """Hash a password using Argon2id."""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a candidate password against an Argon2id hash in constant-time work."""
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Check whether stored password hash parameters should be upgraded."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_opaque_token(nbytes: int = 32) -> str:
    """Generate a cryptographically secure URL-safe random token."""
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    """Hash a secret token with SHA-256 hex digest for storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def hash_client_ip(client_ip: str | None) -> str | None:
    """Compute a keyed HMAC-SHA256 digest of client IP for privacy-preserving audit trails."""
    if not client_ip:
        return None
    key = _jwt_signing_key()
    return hmac.new(key, client_ip.encode("utf-8"), hashlib.sha256).hexdigest()


def _jwt_signing_key() -> bytes:
    raw = settings.secret_key.encode("utf-8")
    # Ensure HMAC key length >= 32 bytes cleanly even in development with short SECRET_KEY,
    # while production settings validator strictly requires >= 32 non-default chars.
    if len(raw) < 32:
        return hashlib.sha256(raw).digest()
    return raw


def create_access_token(
    *,
    user_id: UUID,
    session_id: UUID,
    token_version: int,
    roles: list[str],
    expires_delta: timedelta | None = None,
) -> tuple[str, datetime]:
    """Create a signed JWT access token with strict iss/aud/exp/type claims."""
    now = datetime.now(UTC)
    delta = expires_delta or timedelta(minutes=settings.access_token_expire_minutes)
    expires_at = now + delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "tv": int(token_version),
        "roles": list(roles),
        "type": "access",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid4()),
    }
    token = jwt.encode(
        payload,
        _jwt_signing_key(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_at


def create_refresh_token(
    *,
    user_id: UUID,
    session_id: UUID,
    family_id: UUID,
    expires_delta: timedelta | None = None,
) -> tuple[str, datetime]:
    """Create a signed JWT refresh token bound to a session and token family."""
    now = datetime.now(UTC)
    delta = expires_delta or timedelta(days=settings.refresh_token_expire_days)
    expires_at = now + delta
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "sid": str(session_id),
        "fid": str(family_id),
        "type": "refresh",
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": generate_opaque_token(24),
    }
    token = jwt.encode(
        payload,
        _jwt_signing_key(),
        algorithm=settings.jwt_algorithm,
    )
    return token, expires_at


def decode_jwt_token(token: str, *, expected_type: str) -> dict[str, Any]:
    """Validate JWT signature, issuer, audience, expiration, and required claims."""
    try:
        payload = jwt.decode(
            token,
            _jwt_signing_key(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "type", "sid"]},
        )
    except InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token type.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        UUID(str(payload.get("sub")))
        UUID(str(payload.get("sid")))
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed token subject or session claim.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return payload


def set_auth_cookies(
    response: Response,
    *,
    access_token: str,
    refresh_token: str,
    csrf_token: str,
) -> None:
    """Attach HTTP-only auth cookies plus readable CSRF double-submit cookie."""
    cookie_kwargs: dict[str, Any] = {
        "secure": settings.cookie_secure,
        "samesite": settings.cookie_samesite,
    }
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain

    response.set_cookie(
        key=settings.access_cookie_name,
        value=access_token,
        httponly=True,
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
        **cookie_kwargs,
    )
    response.set_cookie(
        key=settings.refresh_cookie_name,
        value=refresh_token,
        httponly=True,
        path=f"{settings.api_v1_prefix}/auth",
        max_age=settings.refresh_token_expire_days * 86400,
        **cookie_kwargs,
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        path="/",
        max_age=settings.refresh_token_expire_days * 86400,
        **cookie_kwargs,
    )


def clear_auth_cookies(response: Response) -> None:
    """Clear authentication and CSRF cookies on logout or session termination."""
    cookie_kwargs: dict[str, Any] = {}
    if settings.cookie_domain:
        cookie_kwargs["domain"] = settings.cookie_domain
    response.delete_cookie(key=settings.access_cookie_name, path="/", **cookie_kwargs)
    response.delete_cookie(
        key=settings.refresh_cookie_name,
        path=f"{settings.api_v1_prefix}/auth",
        **cookie_kwargs,
    )
    response.delete_cookie(key=settings.csrf_cookie_name, path="/", **cookie_kwargs)


def constant_time_equals(a: str | None, b: str | None) -> bool:
    """Safely compare two secret/CSRF strings in constant time."""
    if not a or not b:
        return False
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))
