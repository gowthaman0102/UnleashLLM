"""Comprehensive Phase 8 tests: authentication, sessions, CSRF, RBAC, IDOR, and security guards."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import Settings, settings
from app.core.security import (
    create_access_token,
    hash_token,
    register_password_reset_delivery_hook,
)
from app.db.session import SessionLocal
from app.main import app
from app.models.auth import (
    AuthAuditEvent,
    PasswordResetToken,
    UserSession,
)
from app.models.commitment import Commitment
from app.models.evidence import Evidence
from app.models.finding import Finding
from app.models.project import Project
from app.models.user import User
from app.services import report_job_manager
from app.services.project_service import delete_project
from app.services.storage_service import resolve_stored_upload_path
from tests.auth_helpers import create_test_auth_user

STRONG_PW = "TerraTrace!2026#Secure"
STRONG_PW_2 = "TerraTrace!2026#Rotated"


def _cleanup_users_and_emails(
    db, *, emails: list[str], project_ids: list[UUID]
) -> None:
    users = list(db.scalars(select(User).where(User.email.in_(emails))).all())
    user_ids = [u.id for u in users]
    if user_ids or emails:
        db.query(AuthAuditEvent).filter(
            AuthAuditEvent.target_email.in_(emails)
            | AuthAuditEvent.user_id.in_(user_ids)
            | AuthAuditEvent.actor_id.in_(user_ids)
        ).delete(synchronize_session=False)
    for pid in project_ids:
        if db.get(Project, pid) is not None:
            delete_project(db, pid)
    for user in users:
        db.delete(user)
    db.commit()


def test_auth_registration_login_csrf_rotation_reuse_and_logout() -> None:
    email = f"phase8-lifecycle-{uuid4().hex[:8]}@terratrace.test"
    try:
        with TestClient(app) as client:
            # 1. Unauthenticated access rejected + security headers present
            me_unauth = client.get("/api/v1/auth/me")
            assert me_unauth.status_code == 401
            assert me_unauth.headers["x-content-type-options"] == "nosniff"
            assert me_unauth.headers["x-frame-options"] == "DENY"
            assert "default-src 'none'" in me_unauth.headers["content-security-policy"]

            # 2. Password policy & privilege-escalation field blocking during registration
            weak_pw = client.post(
                "/api/v1/auth/register",
                json={"email": email, "full_name": "Test User", "password": "short"},
            )
            assert weak_pw.status_code == 422

            esc_reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "full_name": "Test User",
                    "password": STRONG_PW,
                    "role": "administrator",
                },
            )
            assert esc_reg.status_code == 422

            # 3. Valid registration defaults to stakeholder & stores Argon2id hash
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "full_name": "Phase8 Tester",
                    "password": STRONG_PW,
                },
            )
            assert reg.status_code == 201
            reg_body = reg.json()
            assert reg_body["email"] == email
            assert reg_body["role"] == "stakeholder"
            assert reg_body["roles"] == ["stakeholder"]
            assert "password_hash" not in reg_body

            with SessionLocal() as db:
                db_user = db.scalar(select(User).where(User.email == email))
                assert db_user is not None
                assert db_user.password_hash.startswith("$argon2id$")
                user_id = db_user.id

            # 4. Duplicate registration rejected cleanly (409)
            dup = client.post(
                "/api/v1/auth/register",
                json={"email": email, "full_name": "Dup", "password": STRONG_PW},
            )
            assert dup.status_code == 409

            # 5. Wrong password & nonexistent user yield uniform 401 message (no enumeration)
            bad_pw = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "WrongPassword!99"},
            )
            bad_user = client.post(
                "/api/v1/auth/login",
                json={
                    "email": f"missing-{uuid4().hex[:6]}@terratrace.test",
                    "password": STRONG_PW,
                },
            )
            assert bad_pw.status_code == 401
            assert bad_user.status_code == 401
            assert (
                bad_pw.json()["error"]["message"] == bad_user.json()["error"]["message"]
            )

            # 6. Login issues HTTP-only cookies & CSRF token (no raw refresh token in JSON)
            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": STRONG_PW},
            )
            assert login_res.status_code == 200
            assert "no-store" in login_res.headers.get("cache-control", "")
            login_body = login_res.json()
            assert login_body["token_type"] == "cookie"
            assert "refresh_token" not in login_body
            assert "access_token" not in login_body
            csrf_1 = login_body["csrf_token"]
            access_cookie_1 = client.cookies.get(settings.access_cookie_name)
            refresh_cookie_1 = client.cookies.get(settings.refresh_cookie_name)
            assert access_cookie_1
            assert refresh_cookie_1

            # 7. Cookie auth succeeds on safe GET
            me_ok = client.get("/api/v1/auth/me")
            assert me_ok.status_code == 200
            assert me_ok.json()["id"] == str(user_id)

            # 8. State-changing cookie request without / with wrong CSRF header blocked (403)
            no_csrf = client.patch(
                "/api/v1/auth/me", json={"full_name": "Should Fail Without CSRF"}
            )
            assert no_csrf.status_code == 403
            bad_csrf = client.patch(
                "/api/v1/auth/me",
                headers={"X-CSRF-Token": "tampered-csrf-value"},
                json={"full_name": "Should Fail Bad CSRF"},
            )
            assert bad_csrf.status_code == 403

            ok_patch = client.patch(
                "/api/v1/auth/me",
                headers={"X-CSRF-Token": csrf_1},
                json={"full_name": "Phase8 Updated Tester"},
            )
            assert ok_patch.status_code == 200
            assert ok_patch.json()["full_name"] == "Phase8 Updated Tester"

            # 9. Invalid / expired / wrong-type JWT checks
            expired_jwt, _ = create_access_token(
                user_id=user_id,
                session_id=UUID(login_body["session_id"]),
                token_version=1,
                roles=["stakeholder"],
                expires_delta=timedelta(minutes=-5),
            )
            assert (
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {expired_jwt}"},
                ).status_code
                == 401
            )
            assert (
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": "Bearer invalid.jwt.token"},
                ).status_code
                == 401
            )
            # Passing refresh token as Bearer access token rejected (wrong token type)
            assert (
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {refresh_cookie_1}"},
                ).status_code
                == 401
            )

            # 10. Refresh token rotation & replay/reuse family revocation
            refresh_res = client.post(
                "/api/v1/auth/refresh",
                headers={"X-CSRF-Token": csrf_1},
            )
            assert refresh_res.status_code == 200
            csrf_2 = refresh_res.json()["csrf_token"]
            refresh_cookie_2 = client.cookies.get(settings.refresh_cookie_name)
            assert refresh_cookie_2 and refresh_cookie_2 != refresh_cookie_1

            # Replaying old rotated refresh_cookie_1 must return 401 AND revoke entire family!
            with TestClient(app) as attacker:
                attacker.cookies.set(
                    settings.refresh_cookie_name,
                    refresh_cookie_1,
                    path=f"{settings.api_v1_prefix}/auth",
                )
                attacker.cookies.set(settings.csrf_cookie_name, csrf_2)
                replay = attacker.post(
                    "/api/v1/auth/refresh",
                    headers={"X-CSRF-Token": csrf_2},
                )
                assert replay.status_code == 401

            # Now even refresh_cookie_2 in legitimate client must be revoked
            after_reuse = client.post(
                "/api/v1/auth/refresh",
                headers={"X-CSRF-Token": csrf_2},
            )
            assert after_reuse.status_code == 401
            assert client.get("/api/v1/auth/me").status_code == 401

            # 11. Fresh login -> logout invalidates session and rejects replayed token
            login_2 = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": STRONG_PW},
            )
            assert login_2.status_code == 200
            csrf_3 = login_2.json()["csrf_token"]
            sid_3 = UUID(login_2.json()["session_id"])
            with SessionLocal() as db:
                current_tv = db.get(User, user_id).token_version
            reissued_access, _ = create_access_token(
                user_id=user_id,
                session_id=sid_3,
                token_version=current_tv,
                roles=["stakeholder"],
            )
            assert (
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {reissued_access}"},
                ).status_code
                == 200
            )
            logout_res = client.post(
                "/api/v1/auth/logout",
                headers={"X-CSRF-Token": csrf_3},
            )
            assert logout_res.status_code == 204
            # Replay after logout must fail cleanly
            assert (
                client.get(
                    "/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {reissued_access}"},
                ).status_code
                == 401
            )
    finally:
        with SessionLocal() as db:
            _cleanup_users_and_emails(db, emails=[email], project_ids=[])


def test_password_change_forgot_reset_lockout_and_rate_limiting(monkeypatch) -> None:
    email = f"phase8-reset-{uuid4().hex[:8]}@terratrace.test"
    captured: list[tuple[str, str, datetime]] = []
    register_password_reset_delivery_hook(
        lambda target_email, token, exp: captured.append((target_email, token, exp))
    )
    try:
        with TestClient(app) as client:
            reg = client.post(
                "/api/v1/auth/register",
                json={
                    "email": email,
                    "full_name": "Reset Tester",
                    "password": STRONG_PW,
                },
            )
            assert reg.status_code == 201

            login_res = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": STRONG_PW},
            )
            assert login_res.status_code == 200
            csrf = login_res.json()["csrf_token"]
            old_sid = UUID(login_res.json()["session_id"])

            # Wrong current password rejected
            bad_chg = client.post(
                "/api/v1/auth/change-password",
                headers={"X-CSRF-Token": csrf},
                json={
                    "current_password": "WrongPassword!99",
                    "new_password": STRONG_PW_2,
                },
            )
            assert bad_chg.status_code == 401

            # Valid password change rotates session and invalidates old session
            ok_chg = client.post(
                "/api/v1/auth/change-password",
                headers={"X-CSRF-Token": csrf},
                json={"current_password": STRONG_PW, "new_password": STRONG_PW_2},
            )
            assert ok_chg.status_code == 200
            new_csrf = ok_chg.json()["csrf_token"]
            assert UUID(ok_chg.json()["session_id"]) != old_sid

            with SessionLocal() as db:
                old_sess = db.get(UserSession, old_sid)
                assert old_sess is not None and old_sess.revoked_at is not None

            assert (
                client.post(
                    "/api/v1/auth/logout",
                    headers={"X-CSRF-Token": new_csrf},
                ).status_code
                == 204
            )

            # Forgot password hides existence (202 identical for valid and missing emails)
            fp_missing = client.post(
                "/api/v1/auth/forgot-password",
                json={"email": f"nobody-{uuid4().hex[:6]}@terratrace.test"},
            )
            fp_valid = client.post(
                "/api/v1/auth/forgot-password",
                json={"email": email},
            )
            assert fp_missing.status_code == 202
            assert fp_valid.status_code == 202
            assert fp_missing.json() == fp_valid.json()
            assert "token" not in json.dumps(fp_valid.json()).lower()
            assert len(captured) == 1
            raw_token = captured[0][1]

            # DB stores SHA-256 hash only, never raw token
            with SessionLocal() as db:
                reset_row = db.scalar(
                    select(PasswordResetToken).where(
                        PasswordResetToken.token_hash == hash_token(raw_token)
                    )
                )
                assert reset_row is not None
                assert reset_row.used_at is None
                # Simulate expired reset token
                reset_row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
                db.commit()

            expired_reset = client.post(
                "/api/v1/auth/reset-password",
                json={"token": raw_token, "new_password": STRONG_PW},
            )
            assert expired_reset.status_code == 400

            with SessionLocal() as db:
                reset_row = db.scalar(
                    select(PasswordResetToken).where(
                        PasswordResetToken.token_hash == hash_token(raw_token)
                    )
                )
                reset_row.expires_at = datetime.now(UTC) + timedelta(minutes=20)
                db.commit()

            # Valid single-use reset succeeds, and second attempt fails!
            ok_reset = client.post(
                "/api/v1/auth/reset-password",
                json={"token": raw_token, "new_password": STRONG_PW},
            )
            assert ok_reset.status_code == 204
            reuse_reset = client.post(
                "/api/v1/auth/reset-password",
                json={"token": raw_token, "new_password": STRONG_PW_2},
            )
            assert reuse_reset.status_code == 400

            # Brute-force account lockout after configured failed logins
            monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 100)
            for idx in range(settings.max_failed_login_attempts):
                res = client.post(
                    "/api/v1/auth/login",
                    json={"email": email, "password": "BadPassword!123"},
                )
                if idx < settings.max_failed_login_attempts - 1:
                    assert res.status_code == 401
                else:
                    assert res.status_code == 429

            # Even correct password blocked while locked
            locked_correct = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": STRONG_PW},
            )
            assert locked_correct.status_code == 429

            # Explicit endpoint rate-limit check returns 429 + Retry-After
            from app.core.rate_limiter import auth_rate_limiter

            auth_rate_limiter.reset()
            monkeypatch.setattr(settings, "auth_rate_limit_per_minute", 5)
            responses = [
                client.post(
                    "/api/v1/auth/login",
                    json={
                        "email": f"rl-{uuid4().hex[:4]}@terratrace.test",
                        "password": "x",
                    },
                )
                for _ in range(7)
            ]
            assert [r.status_code for r in responses[:5]] == [401] * 5
            assert responses[5].status_code == 429
            assert "retry-after" in responses[5].headers
    finally:
        register_password_reset_delivery_hook(None)
        with SessionLocal() as db:
            _cleanup_users_and_emails(db, emails=[email], project_ids=[])


def test_rbac_project_isolation_idor_downloads_and_admin_controls(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "report_dir", str(tmp_path / "reports"))

    project_ids: list[UUID] = []
    emails: list[str] = []
    try:
        with SessionLocal() as db:
            admin = create_test_auth_user(db, role="administrator")
            owner_a = create_test_auth_user(db, role="project_owner")
            owner_b = create_test_auth_user(db, role="project_owner")
            reviewer_a = create_test_auth_user(db, role="reviewer")
            stakeholder_a = create_test_auth_user(db, role="stakeholder")
            emails.extend(
                [
                    admin.email,
                    owner_a.email,
                    owner_b.email,
                    reviewer_a.email,
                    stakeholder_a.email,
                ]
            )

            with TestClient(app) as client:
                # 1. Stakeholder cannot create projects (403)
                assert (
                    client.post(
                        "/api/v1/projects",
                        headers=stakeholder_a.headers,
                        json={
                            "name": "Unauthorized Proj",
                            "project_type": "Solar",
                            "proponent": "Blocked",
                            "location": "Salem",
                        },
                    ).status_code
                    == 403
                )

                # 2. Owner A creates Project A -> gets automatic project_owner membership
                proj_a_res = client.post(
                    "/api/v1/projects",
                    headers=owner_a.headers,
                    json={
                        "name": f"Phase8 Project A {uuid4().hex[:6]}",
                        "project_type": "Energy",
                        "proponent": "Alpha Solar",
                        "location": "Salem",
                        "state": "Tamil Nadu",
                    },
                )
                assert proj_a_res.status_code == 201
                proj_a_id = UUID(proj_a_res.json()["id"])
                project_ids.append(proj_a_id)

                # Owner B creates Project B
                proj_b_res = client.post(
                    "/api/v1/projects",
                    headers=owner_b.headers,
                    json={
                        "name": f"Phase8 Project B {uuid4().hex[:6]}",
                        "project_type": "Mining",
                        "proponent": "Beta Minerals",
                        "location": "Madurai",
                        "state": "Tamil Nadu",
                    },
                )
                assert proj_b_res.status_code == 201
                proj_b_id = UUID(proj_b_res.json()["id"])
                project_ids.append(proj_b_id)

                # 3. Assign Reviewer A (reviewer) & Stakeholder A (stakeholder) to Project A
                assert (
                    client.post(
                        f"/api/v1/projects/{proj_a_id}/members",
                        headers=owner_a.headers,
                        json={
                            "email": reviewer_a.email,
                            "project_role": "reviewer",
                        },
                    ).status_code
                    == 201
                )
                assert (
                    client.post(
                        f"/api/v1/projects/{proj_a_id}/members",
                        headers=owner_a.headers,
                        json={
                            "email": stakeholder_a.email,
                            "project_role": "stakeholder",
                        },
                    ).status_code
                    == 201
                )

                # Anti-escalation: Owner A CANNOT grant reviewer role to Stakeholder A or self!
                assert (
                    client.post(
                        f"/api/v1/projects/{proj_a_id}/members",
                        headers=owner_a.headers,
                        json={
                            "email": stakeholder_a.email,
                            "project_role": "reviewer",
                        },
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        f"/api/v1/projects/{proj_a_id}/members",
                        headers=owner_a.headers,
                        json={
                            "email": owner_a.email,
                            "project_role": "reviewer",
                        },
                    ).status_code
                    == 403
                )

                # 4. Owner A uploads document and runs report; seed commitments/evidence/finding
                up_res = client.post(
                    f"/api/v1/projects/{proj_a_id}/documents",
                    headers=owner_a.headers,
                    files={
                        "file": (
                            "ec_a.txt",
                            b"Plant 2000 native trees in Project A.",
                            "text/plain",
                        )
                    },
                    data={"document_role": "commitment_source"},
                )
                assert up_res.status_code == 201
                doc_a_id = UUID(up_res.json()["id"])

                c_approved = Commitment(
                    project_id=proj_a_id,
                    document_id=doc_a_id,
                    statement="Plant 2000 trees.",
                    category="afforestation_and_greenbelt",
                    target_quantity=Decimal("2000"),
                    unit="trees",
                    review_status="pending_review",
                    is_active=True,
                )
                ev_pending = Evidence(
                    project_id=proj_a_id,
                    source_document_id=doc_a_id,
                    evidence_type="monitoring_report",
                    title="Unverified sapling count",
                    review_status="pending_review",
                    is_active=True,
                )
                ev_approved = Evidence(
                    project_id=proj_a_id,
                    source_document_id=doc_a_id,
                    evidence_type="monitoring_report",
                    title="Verified sapling count",
                    review_status="approved",
                    reviewed_at=datetime.now(UTC),
                    is_active=True,
                )
                db.add_all([c_approved, ev_pending, ev_approved])
                db.flush()
                finding_a = Finding(
                    project_id=proj_a_id,
                    commitment_id=c_approved.id,
                    evidence_id=ev_approved.id,
                    finding_type="quantity_shortfall",
                    classification="shortfall",
                    discrepancy_status="potential_discrepancy",
                    original_statement="Plant 2000 trees.",
                    later_statement="Reported partial progress.",
                    difference="Partial progress reported vs 2000 trees",
                    explanation="Pending human review.",
                    review_status="pending_review",
                    is_active=True,
                )
                db.add(finding_a)
                db.commit()

                # Separation of duties: Owner A CANNOT review commitment, evidence, or finding!
                assert (
                    client.post(
                        f"/api/v1/commitments/{c_approved.id}/review",
                        headers=owner_a.headers,
                        json={
                            "decision": "approved",
                            "comments": "Self-approve attempt",
                        },
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        f"/api/v1/evidence/{ev_pending.id}/review",
                        headers=owner_a.headers,
                        json={"decision": "approved"},
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        f"/api/v1/findings/{finding_a.id}/review",
                        headers=owner_a.headers,
                        json={"decision": "approved"},
                    ).status_code
                    == 403
                )

                # Reviewer A CAN review commitment (403 on project deletion)
                rev_res = client.post(
                    f"/api/v1/commitments/{c_approved.id}/review",
                    headers=reviewer_a.headers,
                    json={
                        "decision": "approved",
                        "comments": "Verified by Reviewer A.",
                    },
                )
                assert rev_res.status_code == 200
                assert (
                    client.delete(
                        f"/api/v1/projects/{proj_a_id}",
                        headers=reviewer_a.headers,
                    ).status_code
                    == 403
                )

                # Owner A creates a project report (blocked from portfolio report)
                assert (
                    client.post(
                        "/api/v1/reports",
                        headers=owner_a.headers,
                        json={
                            "report_type": "portfolio_accountability",
                            "language": "en",
                        },
                    ).status_code
                    == 403
                )
                rep_res = client.post(
                    "/api/v1/reports",
                    headers=owner_a.headers,
                    json={
                        "report_type": "project_accountability",
                        "project_id": str(proj_a_id),
                        "language": "en",
                    },
                )
                assert rep_res.status_code == 202
                rep_a_id = UUID(rep_res.json()["id"])
                report_job_manager.wait_for_report_job(rep_a_id)

                # 5. Stakeholder A can read approved records & downloads, NOT unapproved evidence or mutating APIs
                assert (
                    client.get(
                        f"/api/v1/projects/{proj_a_id}",
                        headers=stakeholder_a.headers,
                    ).status_code
                    == 200
                )
                assert (
                    client.get(
                        f"/api/v1/documents/{doc_a_id}/download",
                        headers=stakeholder_a.headers,
                    ).status_code
                    == 200
                )
                assert (
                    client.get(
                        f"/api/v1/reports/{rep_a_id}/download/pdf",
                        headers=stakeholder_a.headers,
                    ).status_code
                    == 200
                )
                # Stakeholder cannot see unapproved evidence directly or filter pending_review
                assert (
                    client.get(
                        f"/api/v1/evidence/{ev_pending.id}",
                        headers=stakeholder_a.headers,
                    ).status_code
                    == 403
                )
                assert (
                    client.get(
                        f"/api/v1/projects/{proj_a_id}/evidence?review_status=pending_review",
                        headers=stakeholder_a.headers,
                    ).status_code
                    == 403
                )
                ev_list = client.get(
                    f"/api/v1/projects/{proj_a_id}/evidence",
                    headers=stakeholder_a.headers,
                )
                assert ev_list.status_code == 200
                assert [item["id"] for item in ev_list.json()] == [str(ev_approved.id)]

                # 6. Cross-project IDOR & unauthorized download attacks by Owner B
                for method, path in (
                    ("GET", f"/api/v1/projects/{proj_a_id}"),
                    ("PATCH", f"/api/v1/projects/{proj_a_id}"),
                    ("GET", f"/api/v1/projects/{proj_a_id}/documents"),
                    ("GET", f"/api/v1/documents/{doc_a_id}/download"),
                    ("GET", f"/api/v1/commitments/{c_approved.id}"),
                    ("GET", f"/api/v1/evidence/{ev_approved.id}"),
                    ("GET", f"/api/v1/analytics/projects/{proj_a_id}"),
                    ("GET", f"/api/v1/geospatial/map?project_id={proj_a_id}"),
                    ("GET", f"/api/v1/reports/{rep_a_id}"),
                    ("GET", f"/api/v1/reports/{rep_a_id}/download/pdf"),
                    ("GET", f"/api/v1/reports/{rep_a_id}/export/csv"),
                    ("GET", f"/api/v1/reports/{rep_a_id}/export/json"),
                ):
                    kwargs = {"json": {"name": "Hijack"}} if method == "PATCH" else {}
                    resp = client.request(
                        method, path, headers=owner_b.headers, **kwargs
                    )
                    assert resp.status_code == 403, (
                        f"{method} {path} returned {resp.status_code}"
                    )

                # Owner B's portfolio queries isolate strictly to Project B
                b_projects = client.get(
                    "/api/v1/projects", headers=owner_b.headers
                ).json()
                assert [p["id"] for p in b_projects] == [str(proj_b_id)]
                b_analytics = client.get(
                    "/api/v1/analytics/overview", headers=owner_b.headers
                ).json()
                assert [
                    r["project_id"] for r in b_analytics["project_comparisons"]
                ] == [str(proj_b_id)]

                # 7. Admin controls: roles, permissions, sessions, deactivation, audit, last-admin safety
                roles_res = client.get("/api/v1/admin/roles", headers=admin.headers)
                assert roles_res.status_code == 200
                assert {r["name"] for r in roles_res.json()} == {
                    "administrator",
                    "project_owner",
                    "reviewer",
                    "stakeholder",
                }
                perms_res = client.get(
                    "/api/v1/admin/permissions", headers=admin.headers
                )
                assert perms_res.status_code == 200
                assert len(perms_res.json()) >= 35

                # Last active administrator check only runs if only 1 admin exists in DB;
                # verify explicit self-role demotion check cleanly against isolated non-empty count
                only_admin_count = (
                    db.query(User)
                    .filter(User.role == "administrator", User.is_active.is_(True))
                    .count()
                )
                if only_admin_count == 1:
                    assert (
                        client.put(
                            f"/api/v1/admin/users/{admin.user_id}/roles",
                            headers=admin.headers,
                            json={"roles": ["stakeholder"]},
                        ).status_code
                        == 409
                    )
                    assert (
                        client.patch(
                            f"/api/v1/admin/users/{admin.user_id}/status",
                            headers=admin.headers,
                            json={"is_active": False},
                        ).status_code
                        == 409
                    )

                # Non-admin blocked from /admin routes
                assert (
                    client.get(
                        "/api/v1/admin/users", headers=owner_a.headers
                    ).status_code
                    == 403
                )
                assert (
                    client.get(
                        "/api/v1/admin/audit-events", headers=reviewer_a.headers
                    ).status_code
                    == 403
                )

                # Admin revokes Owner A's session -> immediately invalidates Bearer token
                rev_sess = client.post(
                    f"/api/v1/admin/sessions/{owner_a.session_id}/revoke",
                    headers=admin.headers,
                )
                assert rev_sess.status_code == 200
                assert (
                    client.get("/api/v1/projects", headers=owner_a.headers).status_code
                    == 401
                )

                # Admin deactivates Owner B -> immediately invalidates Bearer token
                deact = client.patch(
                    f"/api/v1/admin/users/{owner_b.user_id}/status",
                    headers=admin.headers,
                    json={"is_active": False, "reason": "Security test deactivation"},
                )
                assert deact.status_code == 200
                assert deact.json()["is_active"] is False
                assert (
                    client.get("/api/v1/projects", headers=owner_b.headers).status_code
                    == 401
                )

                # SQLi attempt in project & user search does not leak or fail
                sqli_res = client.get(
                    "/api/v1/projects?search=' OR 1=1 --", headers=admin.headers
                )
                assert sqli_res.status_code == 200
                sqli_users = client.get(
                    "/api/v1/admin/users?search='; DROP TABLE users; --",
                    headers=admin.headers,
                )
                assert sqli_users.status_code == 200

                # Audit events captured unauthorized_access and administrative changes without secrets
                audits = client.get(
                    "/api/v1/admin/audit-events?limit=100", headers=admin.headers
                )
                assert audits.status_code == 200
                event_types = {e["event_type"] for e in audits.json()}
                assert "auth.unauthorized_access" in event_types
                assert "auth.session_revoked" in event_types
                assert "auth.account_deactivated" in event_types
                serialized_audits = json.dumps(audits.json())
                assert STRONG_PW not in serialized_audits
                assert "password_hash" not in serialized_audits
                for ev_row in audits.json():
                    assert "password" not in ev_row["details"]
                    assert "token" not in ev_row["details"]
    finally:
        with SessionLocal() as db:
            _cleanup_users_and_emails(db, emails=emails, project_ids=project_ids)
            for path in tmp_path.glob("*"):
                if path.is_file():
                    path.unlink()


def test_request_size_limit_path_traversal_and_production_settings_guards() -> None:
    # 1. Path traversal guard on document storage download
    try:
        resolve_stored_upload_path("../../.env", "text/plain")
    except Exception as exc:
        assert getattr(exc, "status_code", None) == 404
    else:
        raise AssertionError("Traversal path should be rejected")

    # 2. Oversized Content-Length JSON request blocked with 413
    with TestClient(app) as client:
        oversized = client.post(
            "/api/v1/auth/login",
            headers={
                "Content-Type": "application/json",
                "Content-Length": str(settings.max_json_body_bytes + 1024),
            },
            content=b"{}",
        )
        assert oversized.status_code == 413

    # 3. Production configuration validator rejects weak SECRET_KEY / insecure cookies / wildcard CORS
    for bad_kwargs in (
        {
            "APP_ENV": "production",
            "SECRET_KEY": "change-me",
            "COOKIE_SECURE": True,
        },
        {
            "APP_ENV": "production",
            "SECRET_KEY": "A" * 40,
            "COOKIE_SECURE": False,
        },
        {
            "APP_ENV": "production",
            "SECRET_KEY": "A" * 40,
            "COOKIE_SECURE": True,
            "BACKEND_CORS_ORIGINS": "*",
        },
    ):
        try:
            Settings(_env_file=None, **bad_kwargs)
        except ValidationError:
            pass
        else:
            raise AssertionError(f"Weak production settings allowed: {bad_kwargs}")

    # Valid hardened production config accepted
    prod = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="S" * 48,
        COOKIE_SECURE=True,
        BACKEND_CORS_ORIGINS="https://terratrace.example.org",
    )
    assert prod.cookie_secure is True
