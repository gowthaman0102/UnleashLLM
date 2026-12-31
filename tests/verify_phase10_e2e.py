"""Phase 10 release E2E verification across User Journeys A-D and Docker Compose.

Runs against an isolated Compose project (`terratrace_p10_e2e_*`) on ports 18080/18443
so pre-existing host databases, storage files, and unrelated containers stay untouched.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import tempfile
import time
from uuid import uuid4

import httpx

from verify_docker_deployment import (
    _compose,
    _copy_local_ollama_model,
    _extract_cookies,
    _run,
    _wait_for_http,
    _wait_for_service_healthy,
)


def _poll_until_done(
    client: httpx.Client, url: str, *, timeout: float = 240.0
) -> dict[str, object]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get(url, timeout=15.0)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") in {"completed", "partial_completed", "failed"}:
            return payload
        time.sleep(2.0)
    raise RuntimeError(f"Timed out polling {url}")


def run_phase10_e2e() -> None:
    project_name = f"terratrace_p10_{uuid4().hex[:6]}"
    http_port = 18080
    https_port = 18443
    pg_password = f"PgP10{uuid4().hex}99"
    redis_password = f"RdP10{uuid4().hex}88"
    secret_key = f"SecP10{uuid4().hex}{uuid4().hex}"
    admin_password = f"Adm!{uuid4().hex[:10]}9A"
    owner_password = f"Own!{uuid4().hex[:10]}9A"
    reviewer_password = f"Rev!{uuid4().hex[:10]}9A"
    stakeholder_password = f"Stk!{uuid4().hex[:10]}9A"
    outsider_password = f"Out!{uuid4().hex[:10]}9A"

    tmp_dir = Path(tempfile.mkdtemp(prefix="terratrace_p10_"))
    env_file = tmp_dir / ".env.p10"
    certs_dir = tmp_dir / "certs"
    backup_dir = tmp_dir / "backups"
    certs_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    base_files = ["docker-compose.yml"]
    prod_files = ["docker-compose.yml", "docker-compose.prod.yml"]
    gpu_files = ["docker-compose.yml", "docker-compose.prod.yml", "docker-compose.gpu.yml"]

    env_file.write_text(
        "\n".join(
            [
                "APP_ENV=development",
                "APP_NAME=TerraTrace AI",
                "APP_VERSION=1.0.0",
                "API_V1_PREFIX=/api/v1",
                "LOG_LEVEL=INFO",
                f"HTTP_PORT={http_port}",
                f"HTTPS_PORT={https_port}",
                "SERVER_NAME=localhost",
                f"TLS_CERTS_DIR={certs_dir.as_posix()}",
                f"HTTPS_REDIRECT_PORT_SUFFIX=:{https_port}",
                "NGINX_CLIENT_MAX_BODY_SIZE=30m",
                f"BACKEND_CORS_ORIGINS=http://localhost:{http_port},https://localhost:{https_port}",
                f"FRONTEND_BASE_URL=http://localhost:{http_port}",
                "NEXT_PUBLIC_API_BASE_URL=",
                "POSTGRES_DB=terratrace_db",
                "POSTGRES_USER=terratrace",
                f"POSTGRES_PASSWORD={pg_password}",
                f"REDIS_PASSWORD={redis_password}",
                "RATE_LIMIT_BACKEND=redis",
                "RATE_LIMIT_FAIL_CLOSED=false",
                f"SECRET_KEY={secret_key}",
                "COOKIE_SECURE=false",
                "COOKIE_SAMESITE=lax",
                "UVICORN_WORKERS=2",
                "FORWARDED_ALLOW_IPS=127.0.0.1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16",
                "OLLAMA_BASE_URL=http://ollama:11434",
                "OLLAMA_ALLOWED_HOSTS=localhost,127.0.0.1,::1,ollama,host.docker.internal",
                "OLLAMA_MODEL=qwen3:4b",
                "OLLAMA_TIMEOUT_SECONDS=120",
                "EMAIL_DELIVERY_MODE=disabled",
                "BACKUP_RETENTION_DAYS=14",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    try:
        print("[1/10] Validating Compose configs (base/prod/gpu) & building v1.0.0 images...")
        _compose(project_name, env_file, base_files, ["config", "-q"])
        _compose(project_name, env_file, prod_files, ["config", "-q"])
        _compose(project_name, env_file, gpu_files, ["config", "-q"])
        _compose(project_name, env_file, base_files, ["build", "backend", "frontend"])

        print("[2/10] Starting PostgreSQL 18, Redis 8, migrating, and starting Ollama (qwen3:4b)...")
        _compose(project_name, env_file, base_files, ["up", "-d", "postgres", "redis"])
        _wait_for_service_healthy(project_name, env_file, base_files, "postgres")
        _wait_for_service_healthy(project_name, env_file, base_files, "redis")
        _compose(
            project_name,
            env_file,
            base_files,
            ["--profile", "ops", "run", "--rm", "migrate"],
        )

        _compose(project_name, env_file, base_files, ["up", "-d", "ollama"])
        _wait_for_service_healthy(project_name, env_file, base_files, "ollama", timeout=60.0)
        listed = _compose(
            project_name, env_file, base_files, ["exec", "-T", "ollama", "ollama", "list"], check=False
        ).stdout.decode("utf-8", errors="replace")
        if "qwen3:4b" not in listed:
            cid = _compose(
                project_name, env_file, base_files, ["ps", "-q", "ollama"]
            ).stdout.decode("utf-8").strip()
            if not _copy_local_ollama_model(cid, "qwen3", "4b"):
                _compose(
                    project_name,
                    env_file,
                    base_files,
                    ["exec", "-T", "ollama", "ollama", "pull", "qwen3:4b"],
                )

        print("[3/10] Starting backend, frontend, and Nginx reverse proxy...")
        _compose(
            project_name, env_file, base_files, ["up", "-d", "backend", "frontend", "proxy"]
        )
        _wait_for_service_healthy(project_name, env_file, base_files, "backend")
        _wait_for_service_healthy(project_name, env_file, base_files, "frontend")
        _wait_for_service_healthy(project_name, env_file, base_files, "proxy")

        base_url = f"http://127.0.0.1:{http_port}"
        origin_url = f"http://localhost:{http_port}"

        print("[4/10] Verifying v1.0.0 health, non-root, port isolation, tagline & routes...")
        _wait_for_http(f"{base_url}/api/v1/health/live")
        health_json = httpx.get(f"{base_url}/api/v1/health", timeout=10.0).json()
        assert health_json["application"]["version"] == "1.0.0", health_json
        ready_json = httpx.get(f"{base_url}/api/v1/health/ready", timeout=10.0).json()
        assert ready_json["status"] == "ready"
        assert ready_json["checks"]["llm"]["model_available"] is True

        landing_html = httpx.get(f"{base_url}/", timeout=10.0).text
        assert "Tracing Promises." in landing_html
        assert "Tracking Promises." not in landing_html
        for route in (
            "/login",
            "/register",
            "/forgot-password",
            "/reset-password",
            "/profile",
            "/admin",
            "/projects",
            "/reports",
            "/analytics",
            "/geospatial",
            "/dashboard",
            "/commitments",
            "/evidence",
            "/accountability",
        ):
            r = httpx.get(f"{base_url}{route}", timeout=10.0)
            assert r.status_code == 200, f"{route} returned {r.status_code}"
            assert "localhost:8000" not in r.text and "backend:8000" not in r.text

        for svc in ("backend", "frontend"):
            uid = _compose(
                project_name, env_file, base_files, ["exec", "-T", svc, "id", "-u"]
            ).stdout.decode("utf-8").strip()
            assert uid != "0", f"{svc} ran as root"
        for hidden_svc in ("postgres", "redis", "ollama", "backend", "frontend"):
            cid = _compose(
                project_name, env_file, base_files, ["ps", "-q", hidden_svc]
            ).stdout.decode("utf-8").strip()
            bindings = json.loads(
                _run(
                    ["docker", "inspect", "--format", "{{json .HostConfig.PortBindings}}", cid]
                ).stdout.decode("utf-8").strip()
                or "{}"
            )
            assert not {k: v for k, v in (bindings or {}).items() if v}

        print("[5/10] User Journey D (Admin bootstrap, user onboarding, roles & sessions)...")
        _compose(
            project_name,
            env_file,
            base_files,
            [
                "exec",
                "-T",
                "-e",
                f"ADMIN_BOOTSTRAP_PASSWORD={admin_password}",
                "backend",
                "python",
                "-m",
                "app.cli",
                "create-admin",
                "--email",
                "admin-p10@terratrace.test",
                "--full-name",
                "P10 Admin",
            ],
        )

        with httpx.Client(base_url=origin_url, timeout=30.0) as adm_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as own_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as rev_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as stk_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as out_c:

            for em, pw, name in (
                ("owner-p10@terratrace.test", owner_password, "P10 Owner"),
                ("reviewer-p10@terratrace.test", reviewer_password, "P10 Reviewer"),
                ("stakeholder-p10@terratrace.test", stakeholder_password, "P10 Stakeholder"),
                ("outsider-p10@terratrace.test", outsider_password, "P10 Outsider"),
            ):
                reg = adm_c.post(
                    "/api/v1/auth/register",
                    json={"email": em, "password": pw, "full_name": name},
                )
                assert reg.status_code == 201 and reg.json()["role"] == "stakeholder"

            adm_login = adm_c.post(
                "/api/v1/auth/login",
                json={"email": "admin-p10@terratrace.test", "password": admin_password},
            )
            assert adm_login.status_code == 200
            adm_c.headers.update({"X-CSRF-Token": _extract_cookies(adm_c)["terratrace_csrf_token"]})

            users = adm_c.get("/api/v1/admin/users").json()
            uid_map = {u["email"]: u["id"] for u in users}
            assert adm_c.put(
                f"/api/v1/admin/users/{uid_map['owner-p10@terratrace.test']}/roles",
                json={"roles": ["project_owner"]},
            ).status_code == 200
            assert adm_c.put(
                f"/api/v1/admin/users/{uid_map['reviewer-p10@terratrace.test']}/roles",
                json={"roles": ["reviewer"]},
            ).status_code == 200

            for cli, em, pw in (
                (own_c, "owner-p10@terratrace.test", owner_password),
                (rev_c, "reviewer-p10@terratrace.test", reviewer_password),
                (stk_c, "stakeholder-p10@terratrace.test", stakeholder_password),
                (out_c, "outsider-p10@terratrace.test", outsider_password),
            ):
                lr = cli.post("/api/v1/auth/login", json={"email": em, "password": pw})
                assert lr.status_code == 200
                cli.headers.update({"X-CSRF-Token": lr.json()["csrf_token"]})

            print("[6/10] User Journey A (Project Owner: project, members, upload, extract, AI, reports)...")
            proj = own_c.post(
                "/api/v1/projects",
                json={
                    "name": "P10 Cauvery Riparian Zone",
                    "project_type": "Forestry",
                    "proponent": "GreenDelta Corp",
                    "location": "Thanjavur",
                    "state": "Tamil Nadu",
                    "latitude": 10.787,
                    "longitude": 79.1378,
                },
            )
            assert proj.status_code == 201
            pid = proj.json()["id"]

            assert own_c.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "reviewer-p10@terratrace.test", "project_role": "reviewer"},
            ).status_code == 201
            assert own_c.post(
                f"/api/v1/projects/{pid}/members",
                json={"email": "stakeholder-p10@terratrace.test", "project_role": "stakeholder"},
            ).status_code == 201

            ec_bytes = (
                b"ENVIRONMENTAL CLEARANCE CONDITIONS\n"
                b"1. GreenDelta Corp shall plant 5000 mangrove trees in Thanjavur by December 31, 2027.\n"
            )
            ec_doc = own_c.post(
                f"/api/v1/projects/{pid}/documents",
                files={"file": ("ec_p10.txt", ec_bytes, "text/plain")},
                data={"document_role": "commitment_source"},
            )
            assert ec_doc.status_code == 201
            ec_doc_id = ec_doc.json()["id"]
            assert own_c.post(f"/api/v1/documents/{ec_doc_id}/extract").status_code == 200

            c_run = own_c.post(f"/api/v1/documents/{ec_doc_id}/commitments/extract")
            assert c_run.status_code == 202
            c_state = _poll_until_done(
                own_c,
                f"/api/v1/documents/{ec_doc_id}/commitment-extraction-runs/{c_run.json()['id']}",
            )
            assert c_state["status"] == "completed", c_state
            comms = own_c.get(f"/api/v1/projects/{pid}/commitments").json()
            assert len(comms) >= 1
            comm_id = comms[0]["id"]
            print(f"    Commitment extracted via {c_state.get('model_name')} (count={len(comms)})", flush=True)

            # Owner cannot self-review (separation of duties)
            assert own_c.post(
                f"/api/v1/commitments/{comm_id}/review",
                json={"decision": "approved"},
            ).status_code == 403

            # Stakeholder cannot see pending commitment before reviewer approves!
            stk_pending = stk_c.get(f"/api/v1/projects/{pid}/commitments").json()
            assert all(c["review_status"] == "approved" for c in stk_pending)
            assert all(c["id"] != comm_id for c in stk_pending)

            # Upload monitoring evidence report
            ev_bytes = (
                b"QUARTERLY MONITORING REPORT (Q1 2026)\n"
                b"Between January 1, 2026 and March 31, 2026, GreenDelta Corp planted 1400 mangrove trees in Thanjavur. Field verification confirmed survival counts.\n"
            )
            ev_doc = own_c.post(
                f"/api/v1/projects/{pid}/documents",
                files={"file": ("evidence_q1.txt", ev_bytes, "text/plain")},
                data={
                    "document_role": "evidence_report",
                    "document_date": "2026-04-01",
                    "reporting_period_start": "2026-01-01",
                    "reporting_period_end": "2026-03-31",
                },
            )
            assert ev_doc.status_code == 201
            ev_doc_id = ev_doc.json()["id"]
            assert own_c.post(f"/api/v1/documents/{ev_doc_id}/extract").status_code == 200
            ev_run = own_c.post(f"/api/v1/documents/{ev_doc_id}/evidence/extract")
            assert ev_run.status_code == 202
            ev_state = _poll_until_done(
                own_c,
                f"/api/v1/documents/{ev_doc_id}/evidence-extraction-runs/{ev_run.json()['id']}",
            )
            assert ev_state["status"] == "completed", ev_state
            ev_items = own_c.get(f"/api/v1/projects/{pid}/evidence").json()
            assert len(ev_items) >= 1
            ev_id = ev_items[0]["id"]
            print(f"    Evidence extracted via {ev_state.get('model_name')} (count={len(ev_items)})", flush=True)

            print("[7/10] User Journey B (Reviewer approvals, finding review, audit history, SoD)...")
            assert rev_c.post(
                f"/api/v1/commitments/{comm_id}/review",
                json={"decision": "approved", "comments": "Verified against EC text."},
            ).status_code == 200
            assert rev_c.post(
                f"/api/v1/evidence/{ev_id}/review",
                json={"decision": "approved", "comments": "Field audit reviewed."},
            ).status_code == 200

            comm_detail = rev_c.get(f"/api/v1/commitments/{comm_id}").json()
            assert len(comm_detail.get("reviews", [])) >= 1
            # Reviewer separation of duties: cannot create/delete projects or access admin
            assert rev_c.post(
                "/api/v1/projects",
                json={"name": "Blocked", "project_type": "Test", "proponent": "X", "location": "Y"},
            ).status_code == 403
            assert rev_c.delete(f"/api/v1/projects/{pid}").status_code == 403
            assert rev_c.get("/api/v1/admin/users").status_code == 403

            # Owner runs accountability analysis after reviewer approvals
            acc_run = own_c.post(f"/api/v1/projects/{pid}/accountability/analyze")
            assert acc_run.status_code == 202
            acc_state = _poll_until_done(
                own_c,
                f"/api/v1/projects/{pid}/accountability-runs/{acc_run.json()['id']}",
            )
            assert acc_state["status"] in {"completed", "partial_completed"}, acc_state
            findings = rev_c.get(f"/api/v1/projects/{pid}/findings").json()
            if findings:
                rev_f = rev_c.post(
                    f"/api/v1/findings/{findings[0]['id']}/review",
                    json={
                        "decision": "approved",
                        "discrepancy_status": "confirmed_discrepancy",
                        "comments": "Confirmed interim shortfall.",
                    },
                )
                assert rev_f.status_code == 200

            # Verify analytics & geospatial endpoints
            an = own_c.get(f"/api/v1/analytics/projects/{pid}").json()
            acc_dash = own_c.get(f"/api/v1/projects/{pid}/accountability").json()
            assert an["indicator_breakdown"] == acc_dash["indicator_breakdown"]
            geo = own_c.get(f"/api/v1/geospatial/map?project_id={pid}").json()
            assert geo["satellite_integration"]["status"] == "unavailable"

            # Generate EN & TA reports and assert updated RBAC disclaimer + tagline
            report_ids: dict[str, str] = {}
            for lang in ("en", "ta"):
                rr = own_c.post(
                    "/api/v1/reports",
                    json={
                        "report_type": "project_accountability",
                        "project_id": pid,
                        "language": lang,
                        "include_ai_summary": False,
                    },
                )
                assert rr.status_code == 202
                rid = rr.json()["id"]
                rst = _poll_until_done(own_c, f"/api/v1/reports/{rid}/status", timeout=90.0)
                assert rst["status"] == "completed", rst
                report_ids[lang] = rid

                pdf_r = own_c.get(f"/api/v1/reports/{rid}/download/pdf")
                csv_r = own_c.get(f"/api/v1/reports/{rid}/download/csv")
                json_r = own_c.get(f"/api/v1/reports/{rid}/download/json")
                assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF-")
                assert csv_r.status_code == 200 and csv_r.content.startswith(b"\xef\xbb\xbf")
                assert json_r.status_code == 200
                snap = json_r.json()
                decoded_json = json.dumps(snap, ensure_ascii=False)
                assert "Single-user prototype" not in decoded_json
                assert "planned for Phase 8" not in decoded_json
                assert "ஒற்றை-பயனர் முன்மாதிரி" not in decoded_json
                assert "கட்டம் 8-இல் சேர்க்கப்படும்" not in decoded_json
                assert "RBAC" in decoded_json
                if lang == "en":
                    import fitz

                    with fitz.open(stream=pdf_r.content, filetype="pdf") as pdf_doc:
                        pdf_text = "\n".join(page.get_text() for page in pdf_doc)
                    assert "Tracing Promises. Verifying Impact." in pdf_text
                    assert "RBAC" in pdf_text
                assert snap.get("metadata", {}).get("language") == lang
                print(
                    f"    Report ({lang}) verified: pdf={len(pdf_r.content)}B, csv={len(csv_r.content)}B",
                    flush=True,
                )

            print("[8/10] User Journey C (Stakeholder approved-only access & 403 denials)...")
            assert stk_c.get(f"/api/v1/projects/{pid}").status_code == 200
            stk_comms = stk_c.get(f"/api/v1/projects/{pid}/commitments").json()
            assert len(stk_comms) >= 1 and all(c["review_status"] == "approved" for c in stk_comms)
            stk_ev = stk_c.get(f"/api/v1/projects/{pid}/evidence").json()
            assert len(stk_ev) >= 1 and all(e["review_status"] == "approved" for e in stk_ev)
            assert stk_c.get(f"/api/v1/reports/{report_ids['en']}/download/pdf").status_code == 200
            # Unauthorized actions must be denied
            assert stk_c.post(
                "/api/v1/projects",
                json={"name": "Nope", "project_type": "X", "proponent": "X", "location": "X"},
            ).status_code == 403
            assert stk_c.delete(f"/api/v1/projects/{pid}").status_code == 403
            assert stk_c.post(
                f"/api/v1/projects/{pid}/documents",
                files={"file": ("nope.txt", b"denied", "text/plain")},
            ).status_code == 403
            assert stk_c.post(
                f"/api/v1/commitments/{comm_id}/review",
                json={"decision": "rejected"},
            ).status_code == 403
            assert stk_c.get("/api/v1/admin/users").status_code == 403
            # Outsider blocked from assigned project & reports
            assert out_c.get(f"/api/v1/projects/{pid}").status_code == 403
            assert out_c.get(f"/api/v1/reports/{report_ids['ta']}/download/pdf").status_code == 403

            print("[9/10] User Journey D (Admin deactivate/reactivate, session revoke, audit trail)...")
            stk_uid = uid_map["stakeholder-p10@terratrace.test"]
            assert adm_c.patch(
                f"/api/v1/admin/users/{stk_uid}/status",
                json={"is_active": False, "reason": "P10 verification"},
            ).status_code == 200
            blocked_login = httpx.post(
                f"{origin_url}/api/v1/auth/login",
                json={"email": "stakeholder-p10@terratrace.test", "password": stakeholder_password},
                timeout=10.0,
            )
            assert blocked_login.status_code in {401, 403}
            assert adm_c.patch(
                f"/api/v1/admin/users/{stk_uid}/status",
                json={"is_active": True, "reason": "P10 reactivate"},
            ).status_code == 200

            stk_relog = stk_c.post(
                "/api/v1/auth/login",
                json={"email": "stakeholder-p10@terratrace.test", "password": stakeholder_password},
            )
            assert stk_relog.status_code == 200
            stk_sessions = adm_c.get(
                f"/api/v1/admin/sessions?user_id={stk_uid}&active_only=true"
            ).json()
            assert len(stk_sessions) >= 1
            sid = stk_sessions[0]["id"]
            assert adm_c.post(f"/api/v1/admin/sessions/{sid}/revoke").status_code == 200
            assert stk_c.get("/api/v1/auth/me").status_code == 401

            audit_events = adm_c.get("/api/v1/admin/audit-events").json()
            event_types = {e["event_type"] for e in audit_events}
            assert len(audit_events) >= 5
            assert any("role" in et for et in event_types), event_types
            assert any("revoke" in et or "session" in et for et in event_types), event_types
            print(f"    Admin audit events verified ({len(audit_events)} events, types={sorted(event_types)})", flush=True)

        print("[10/10] Backup, isolated restore & production HTTPS overlay check...")
        _run(
            [
                "python",
                "scripts/ops.py",
                "-p",
                project_name,
                "--env-file",
                str(env_file),
                "-f",
                "docker-compose.yml",
                "backup",
                "--backup-dir",
                str(backup_dir),
            ]
        )
        dumps = list(backup_dir.glob("*.dump"))
        assert len(dumps) == 1
        _run(
            [
                "python",
                "scripts/ops.py",
                "-p",
                project_name,
                "--env-file",
                str(env_file),
                "-f",
                "docker-compose.yml",
                "restore",
                "--dump-file",
                str(dumps[0]),
                "--target-db",
                "terratrace_p10_restore_verify",
            ]
        )
        counts = _compose(
            project_name,
            env_file,
            base_files,
            [
                "exec",
                "-T",
                "postgres",
                "psql",
                "-t",
                "-A",
                "-U",
                "terratrace",
                "-d",
                "terratrace_p10_restore_verify",
                "-c",
                "SELECT (SELECT count(*) FROM projects), (SELECT count(*) FROM documents), (SELECT count(*) FROM reports);",
            ],
        ).stdout.decode("utf-8").strip()
        assert counts == "1|2|2", f"Expected 1|2|2 in restored DB, got {counts}"

        openssl_bin = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
        _run(
            [
                openssl_bin,
                "req",
                "-x509",
                "-nodes",
                "-newkey",
                "rsa:2048",
                "-days",
                "7",
                "-keyout",
                str(certs_dir / "privkey.pem"),
                "-out",
                str(certs_dir / "fullchain.pem"),
                "-subj",
                "/CN=localhost",
            ]
        )
        _compose(project_name, env_file, prod_files, ["up", "-d", "backend", "frontend", "proxy"])
        _wait_for_service_healthy(project_name, env_file, prod_files, "backend")
        _wait_for_service_healthy(project_name, env_file, prod_files, "frontend")
        _wait_for_service_healthy(project_name, env_file, prod_files, "proxy")

        redir = httpx.get(f"http://127.0.0.1:{http_port}/login", follow_redirects=False, timeout=10.0)
        assert redir.status_code == 301
        https_ready = httpx.get(
            f"https://127.0.0.1:{https_port}/api/v1/health/ready", verify=False, timeout=10.0
        )
        assert https_ready.status_code == 200
        assert len(https_ready.headers.get_list("strict-transport-security")) == 1
        assert httpx.get(f"https://127.0.0.1:{https_port}/docs", verify=False, timeout=10.0).status_code == 404
        with httpx.Client(base_url=f"https://localhost:{https_port}", verify=False, timeout=15.0) as tls_c:
            tl = tls_c.post(
                "/api/v1/auth/login",
                json={"email": "owner-p10@terratrace.test", "password": owner_password},
            )
            assert tl.status_code == 200
            assert all("Secure" in h for h in tl.headers.get_list("set-cookie"))

        # Check weak secret refusal
        weak = _run(
            [
                "docker",
                "run",
                "--rm",
                "-e",
                "APP_ENV=production",
                "-e",
                "SECRET_KEY=change-me",
                "-e",
                "COOKIE_SECURE=true",
                "-e",
                "BACKEND_CORS_ORIGINS=https://terratrace.example.org",
                "terratrace-backend:local",
                "python",
                "-c",
                "import app.core.config",
            ],
            check=False,
        )
        assert weak.returncode != 0
        print("PHASE 10 COMPLETE E2E (JOURNEYS A-D + DOCKER + OLLAMA + HTTPS + BACKUP/RESTORE) PASSED!")
    finally:
        print("Tearing down isolated Phase 10 E2E Compose stack...")
        _compose(project_name, env_file, prod_files, ["down", "-v", "--remove-orphans"], check=False)
        shutil.rmtree(tmp_dir, ignore_errors=True)
        os.environ.pop("COMPOSE_PROJECT_NAME", None)


if __name__ == "__main__":
    run_phase10_e2e()
