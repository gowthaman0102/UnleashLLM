"""Administrative CLI utilities for safe non-hardcoded operator initialization."""

from __future__ import annotations

import argparse
from getpass import getpass
import os
import sys

from sqlalchemy import select

from app.core.rbac import ROLE_ADMINISTRATOR
from app.core.security import hash_password, validate_password_policy
from app.db.session import SessionLocal
from app.models.auth import UserRole
from app.models.user import User
from app.services.auth_service import ensure_rbac_catalog, record_auth_event


def create_admin_account(*, email: str, full_name: str, password: str) -> None:
    """Create or promote an initial administrator safely from CLI/env input."""
    normalized_email = email.strip().lower()
    if "@" not in normalized_email:
        raise ValueError("A valid email address is required.")
    validate_password_policy(password)

    with SessionLocal() as db:
        roles_by_name = ensure_rbac_catalog(db)
        admin_role = roles_by_name[ROLE_ADMINISTRATOR]
        user = db.scalar(select(User).where(User.email == normalized_email))
        if user is None:
            user = User(
                email=normalized_email,
                password_hash=hash_password(password),
                full_name=full_name.strip(),
                role=ROLE_ADMINISTRATOR,
                is_active=True,
                token_version=1,
            )
            db.add(user)
            db.flush()
            action = "auth.cli_admin_created"
        else:
            user.password_hash = hash_password(password)
            user.full_name = full_name.strip() or user.full_name
            user.role = ROLE_ADMINISTRATOR
            user.is_active = True
            user.failed_login_attempts = 0
            user.locked_until = None
            user.token_version += 1
            action = "auth.cli_admin_promoted"

        existing_link = db.scalar(
            select(UserRole).where(
                UserRole.user_id == user.id, UserRole.role_id == admin_role.id
            )
        )
        if existing_link is None:
            db.add(
                UserRole(
                    user_id=user.id,
                    role_id=admin_role.id,
                    assigned_by_id=user.id,
                )
            )
        record_auth_event(
            db,
            event_type=action,
            outcome="success",
            user_id=user.id,
            actor_id=user.id,
            target_email=user.email,
        )
        db.commit()
        print(f"Administrator account ready: {user.email} (id={user.id})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TerraTrace AI management CLI")
    sub = parser.add_subparsers(dest="command", required=True)
    create_cmd = sub.add_parser(
        "create-admin", help="Create or promote an administrator account"
    )
    create_cmd.add_argument("--email", required=True)
    create_cmd.add_argument("--full-name", required=True)

    args = parser.parse_args(argv)
    if args.command == "create-admin":
        password = os.environ.get("ADMIN_BOOTSTRAP_PASSWORD") or getpass(
            "Administrator password: "
        )
        create_admin_account(
            email=args.email, full_name=args.full_name, password=password
        )
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
