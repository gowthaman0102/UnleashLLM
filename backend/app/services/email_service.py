"""Configurable password-reset email delivery via SMTP or safe test outbox."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
import logging
import smtplib
import ssl
import threading
from urllib.parse import urlencode

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DeliveredEmailMessage:
    """Recorded email message stored when EMAIL_DELIVERY_MODE is 'memory'."""

    recipient: str
    sender: str
    subject: str
    text_body: str
    reset_url: str
    expires_at: datetime


_outbox_lock = threading.Lock()
_memory_outbox: list[DeliveredEmailMessage] = []


def clear_memory_outbox() -> None:
    """Clear recorded test messages from the in-memory outbox."""
    with _outbox_lock:
        _memory_outbox.clear()


def get_memory_outbox() -> list[DeliveredEmailMessage]:
    """Return a copy of messages recorded in memory test mode."""
    with _outbox_lock:
        return list(_memory_outbox)


def build_password_reset_url(raw_token: str) -> str:
    """Build the frontend reset-password URL containing the single-use token."""
    base = settings.frontend_base_url.rstrip("/")
    query = urlencode({"token": raw_token})
    return f"{base}/reset-password?{query}"


def _build_reset_message(
    recipient_email: str, raw_token: str, expires_at: datetime
) -> tuple[EmailMessage, str]:
    reset_url = build_password_reset_url(raw_token)
    msg = EmailMessage()
    msg["Subject"] = f"{settings.app_name} — Password Reset Instructions"
    msg["From"] = formataddr((settings.smtp_from_name, settings.smtp_from_email))
    msg["To"] = recipient_email
    expires_iso = expires_at.isoformat()
    body = (
        f"You requested a password reset for your {settings.app_name} account.\n\n"
        f"Use the link below to set a new password (valid until {expires_iso}):\n"
        f"{reset_url}\n\n"
        "If you prefer entering the single-use token manually on the reset page, "
        f"use this token:\n{raw_token}\n\n"
        "If you did not request this password reset, you can safely ignore this email."
    )
    msg.set_content(body)
    return msg, reset_url


def _send_via_smtp(msg: EmailMessage) -> None:
    if not settings.smtp_host:
        raise ValueError("SMTP_HOST is not configured.")
    host = settings.smtp_host.strip()
    port = settings.smtp_port
    timeout = settings.smtp_timeout_seconds
    tls_context = ssl.create_default_context()

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(
            host=host,
            port=port,
            timeout=timeout,
            context=tls_context,
        ) as client:
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password or "")
            client.send_message(msg)
        return

    with smtplib.SMTP(host=host, port=port, timeout=timeout) as client:
        client.ehlo()
        if settings.smtp_use_tls:
            client.starttls(context=tls_context)
            client.ehlo()
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password or "")
        client.send_message(msg)


def deliver_password_reset_email(
    recipient_email: str, raw_token: str, expires_at: datetime
) -> bool:
    """Deliver a password reset token using the configured email mode without logging secrets.

    Returns True when delivered (SMTP or memory test outbox) and False when disabled or failed.
    """
    mode = settings.email_delivery_mode
    if mode == "disabled":
        logger.info(
            "Password reset delivery skipped because EMAIL_DELIVERY_MODE is disabled."
        )
        return False

    msg, reset_url = _build_reset_message(recipient_email, raw_token, expires_at)

    if mode == "memory":
        with _outbox_lock:
            _memory_outbox.append(
                DeliveredEmailMessage(
                    recipient=recipient_email,
                    sender=str(msg["From"]),
                    subject=str(msg["Subject"]),
                    text_body=msg.get_content(),
                    reset_url=reset_url,
                    expires_at=expires_at,
                )
            )
            if len(_memory_outbox) > 200:
                del _memory_outbox[:-200]
        logger.info("Password reset message queued in memory test outbox.")
        return True

    try:
        _send_via_smtp(msg)
        logger.info("Password reset email dispatched via configured SMTP transport.")
        return True
    except (OSError, smtplib.SMTPException, ValueError) as exc:
        # Never log recipient tokens, reset URLs, or SMTP credentials.
        logger.warning(
            "Password reset SMTP delivery failed (%s).",
            type(exc).__name__,
            extra={"exception_type": type(exc).__name__},
        )
        return False
