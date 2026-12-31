"""End-to-end Docker Compose integration, security, persistence, and backup/restore verification.

Runs against an isolated Compose project (`terratrace_e2e`) on non-conflicting host ports
(`18080` HTTP / `18443` HTTPS) so pre-existing local databases, storage, and unrelated
containers on the host remain untouched.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]


def _run(
    cmd: list[str],
    *,
    env: dict[str, str] | None = None,
    stdin_bytes: bytes | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        cmd,
        cwd=ROOT,
        env=merged_env,
        input=stdin_bytes,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode != 0:
        stdout = proc.stdout.decode("utf-8", errors="replace")
        stderr = proc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Command failed ({proc.returncode}): {' '.join(cmd)}\nSTDOUT:\n{stdout}\nSTDERR:\n{stderr}"
        )
    return proc


def _compose(
    project_name: str,
    env_file: Path,
    compose_files: list[str],
    args: list[str],
    *,
    stdin_bytes: bytes | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["docker", "compose", "-p", project_name, "--env-file", str(env_file)]
    for cf in compose_files:
        cmd.extend(["-f", cf])
    cmd.extend(args)
    return _run(cmd, stdin_bytes=stdin_bytes, check=check)


def _wait_for_http(url: str, *, expected_status: int = 200, timeout: float = 90.0) -> httpx.Response:
    deadline = time.monotonic() + timeout
    last_exc: Exception | None = None
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(url, timeout=5.0, verify=False)
            if resp.status_code == expected_status:
                return resp
        except Exception as exc:
            last_exc = exc
        time.sleep(2.0)
    raise RuntimeError(f"Timed out waiting for {url} (last_exc={last_exc})")


def _wait_for_service_healthy(
    project_name: str,
    env_file: Path,
    compose_files: list[str],
    service: str,
    timeout: float = 120.0,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        cid_proc = _compose(
            project_name,
            env_file,
            compose_files,
            ["ps", "-q", service],
            check=False,
        )
        cid = cid_proc.stdout.decode("utf-8").strip()
        if cid:
            status_proc = _run(
                [
                    "docker",
                    "inspect",
                    "--format",
                    "{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}",
                    cid,
                ],
                check=False,
            )
            state = status_proc.stdout.decode("utf-8").strip()
            if state == "healthy":
                return
            if state in {"exited", "dead"}:
                logs = _compose(
                    project_name,
                    env_file,
                    compose_files,
                    ["logs", "--tail", "80", service],
                    check=False,
                ).stdout.decode("utf-8", errors="replace")
                raise RuntimeError(f"Service '{service}' terminated ({state}):\n{logs}")
        time.sleep(2.0)
    raise RuntimeError(f"Timed out waiting for service '{service}' to become healthy.")


def _copy_local_ollama_model(cid: str, model_family: str, tag: str) -> bool:
    """Copy a single Ollama model's manifest and exact digest blobs from host store."""
    host_models = Path.home() / ".ollama" / "models"
    manifest_rel = Path("manifests") / "registry.ollama.ai" / "library" / model_family / tag
    manifest_path = host_models / manifest_rel
    if not manifest_path.is_file():
        return False

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digests = [manifest["config"]["digest"]] + [
        layer["digest"] for layer in manifest.get("layers", [])
    ]
    blob_paths: list[tuple[Path, str]] = []
    for digest in digests:
        fname = digest.replace(":", "-")
        src = host_models / "blobs" / fname
        if not src.is_file():
            return False
        blob_paths.append((src, fname))

    _run(
        [
            "docker",
            "exec",
            cid,
            "mkdir",
            "-p",
            f"/root/.ollama/models/manifests/registry.ollama.ai/library/{model_family}",
            "/root/.ollama/models/blobs",
        ]
    )
    for src, fname in blob_paths:
        _run(["docker", "cp", str(src), f"{cid}:/root/.ollama/models/blobs/{fname}"])
    _run(
        [
            "docker",
            "cp",
            str(manifest_path),
            f"{cid}:/root/.ollama/models/{manifest_rel.as_posix()}",
        ]
    )
    return True


def _extract_cookies(client: httpx.Client) -> dict[str, str]:
    return {c.name: c.value for c in client.cookies.jar}


def verify_deployment(*, skip_ollama_inference: bool = False) -> None:
    project_name = f"terratrace_e2e_{uuid4().hex[:6]}"
    http_port = 18080
    https_port = 18443
    pg_password = f"PgPass{uuid4().hex}99"
    redis_password = f"RdPass{uuid4().hex}88"
    secret_key = f"SecKey{uuid4().hex}{uuid4().hex}"
    admin_password = f"Adm!{uuid4().hex[:10]}9A"
    owner_password = f"Own!{uuid4().hex[:10]}9A"
    reviewer_password = f"Rev!{uuid4().hex[:10]}9A"
    outsider_password = f"Out!{uuid4().hex[:10]}9A"

    tmp_dir = Path(tempfile.mkdtemp(prefix="terratrace_e2e_"))
    env_file = tmp_dir / ".env.e2e"
    certs_dir = tmp_dir / "certs"
    backup_dir = tmp_dir / "backups"
    certs_dir.mkdir(parents=True, exist_ok=True)
    backup_dir.mkdir(parents=True, exist_ok=True)

    compose_files = ["docker-compose.yml"]
    prod_compose_files = ["docker-compose.yml", "docker-compose.prod.yml"]

    env_file.write_text(
        "\n".join(
            [
                "APP_ENV=development",
                "APP_NAME=TerraTrace AI",
                "APP_VERSION=0.1.0",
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
        print("[1/12] Validating Compose & building Docker images...")
        _compose(project_name, env_file, compose_files, ["config", "-q"])
        _compose(project_name, env_file, compose_files, ["build", "backend", "frontend"])

        print("[2/12] Starting PostgreSQL and Redis...")
        _compose(project_name, env_file, compose_files, ["up", "-d", "postgres", "redis"])
        _wait_for_service_healthy(project_name, env_file, compose_files, "postgres")
        _wait_for_service_healthy(project_name, env_file, compose_files, "redis")

        print("[3/12] Running Alembic migrations via one-shot migrate service...")
        _compose(
            project_name,
            env_file,
            compose_files,
            ["--profile", "ops", "run", "--rm", "migrate"],
        )
        mig_cur = _compose(
            project_name,
            env_file,
            compose_files,
            ["--profile", "ops", "run", "--rm", "--no-deps", "migrate", "alembic", "current"],
        ).stdout.decode("utf-8")
        assert "20261230_0012" in mig_cur, f"Unexpected alembic current: {mig_cur}"

        if not skip_ollama_inference:
            print("[4/12] Starting Ollama and verifying model availability...")
            _compose(project_name, env_file, compose_files, ["up", "-d", "ollama"])
            _wait_for_service_healthy(project_name, env_file, compose_files, "ollama", timeout=60.0)
            has_model = _compose(
                project_name,
                env_file,
                compose_files,
                ["exec", "-T", "ollama", "ollama", "list"],
                check=False,
            ).stdout.decode("utf-8", errors="replace")
            if "qwen3:4b" not in has_model:
                cid = _compose(
                    project_name, env_file, compose_files, ["ps", "-q", "ollama"]
                ).stdout.decode("utf-8").strip()
                print("Copying local host qwen3:4b manifest + exact blobs into ollama_models volume...")
                copied = _copy_local_ollama_model(cid, "qwen3", "4b")
                if not copied:
                    print("Host qwen3:4b store incomplete/missing; pulling qwen3:4b inside container...")
                    _compose(
                        project_name,
                        env_file,
                        compose_files,
                        ["exec", "-T", "ollama", "ollama", "pull", "qwen3:4b"],
                    )
            listed_models = _compose(
                project_name,
                env_file,
                compose_files,
                ["exec", "-T", "ollama", "ollama", "list"],
            ).stdout.decode("utf-8")
            assert "qwen3:4b" in listed_models, f"qwen3:4b missing in Ollama: {listed_models}"
        else:
            print("[4/12] Skipping Ollama container startup (--skip-ollama-inference).")

        print("[5/12] Starting FastAPI backend, Next.js frontend, and Nginx proxy...")
        if skip_ollama_inference:
            _compose(project_name, env_file, compose_files, ["up", "-d", "--no-deps", "backend"])
            _wait_for_service_healthy(project_name, env_file, compose_files, "backend")
            _compose(project_name, env_file, compose_files, ["up", "-d", "--no-deps", "frontend"])
            _wait_for_service_healthy(project_name, env_file, compose_files, "frontend")
            _compose(project_name, env_file, compose_files, ["up", "-d", "--no-deps", "proxy"])
            _wait_for_service_healthy(project_name, env_file, compose_files, "proxy")
        else:
            _compose(
                project_name,
                env_file,
                compose_files,
                ["up", "-d", "backend", "frontend", "proxy"],
            )
            _wait_for_service_healthy(project_name, env_file, compose_files, "backend")
            _wait_for_service_healthy(project_name, env_file, compose_files, "frontend")
            _wait_for_service_healthy(project_name, env_file, compose_files, "proxy")

        print("[6/12] Verifying non-root users & non-exposed internal ports...")
        backend_uid = _compose(
            project_name, env_file, compose_files, ["exec", "-T", "backend", "id", "-u"]
        ).stdout.decode("utf-8").strip()
        frontend_uid = _compose(
            project_name, env_file, compose_files, ["exec", "-T", "frontend", "id", "-u"]
        ).stdout.decode("utf-8").strip()
        assert backend_uid != "0", f"Backend must be non-root, got uid={backend_uid}"
        assert frontend_uid != "0", f"Frontend must be non-root, got uid={frontend_uid}"

        for hidden_svc in ("postgres", "redis", "ollama", "backend", "frontend"):
            if hidden_svc == "ollama" and skip_ollama_inference:
                continue
            cid = _compose(
                project_name,
                env_file,
                compose_files,
                ["ps", "-q", hidden_svc],
            ).stdout.decode("utf-8").strip()
            assert cid, f"Missing container id for service '{hidden_svc}'"
            bindings_raw = _run(
                [
                    "docker",
                    "inspect",
                    "--format",
                    "{{json .HostConfig.PortBindings}}",
                    cid,
                ]
            ).stdout.decode("utf-8").strip()
            bindings = json.loads(bindings_raw) if bindings_raw else {}
            published = {k: v for k, v in (bindings or {}).items() if v}
            assert not published, f"{hidden_svc} unexpectedly published host ports: {published}"

        base_url = f"http://127.0.0.1:{http_port}"
        origin_url = f"http://localhost:{http_port}"

        print("[7/12] Verifying health, readiness, and all Next.js routes through proxy...")
        live_r = _wait_for_http(f"{base_url}/api/v1/health/live")
        assert live_r.json()["status"] == "ok"
        assert "X-Request-ID" in live_r.headers
        assert live_r.headers.get("X-Content-Type-Options") == "nosniff"
        assert live_r.headers.get("X-Frame-Options") == "DENY"

        health_r = httpx.get(f"{base_url}/api/v1/health", timeout=5.0)
        assert health_r.status_code == 200 and health_r.json()["database"]["status"] == "healthy"

        ready_r = httpx.get(f"{base_url}/api/v1/health/ready", timeout=10.0)
        assert ready_r.status_code == 200
        ready_json = ready_r.json()
        assert ready_json["status"] == "ready"
        assert ready_json["checks"]["database"]["status"] == "healthy"
        assert ready_json["checks"]["storage"]["status"] == "healthy"
        assert ready_json["checks"]["redis"]["status"] == "healthy"
        if not skip_ollama_inference:
            assert ready_json["checks"]["llm"]["status"] == "healthy"
            assert ready_json["checks"]["llm"]["model_available"] is True
        else:
            assert ready_json["checks"]["llm"]["status"] == "unavailable"

        for route in (
            "/",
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
            page_r = httpx.get(f"{base_url}{route}", timeout=10.0)
            assert page_r.status_code == 200, f"Frontend route {route} returned {page_r.status_code}"
            assert "http://localhost:8000" not in page_r.text, f"Leaked localhost:8000 on {route}"
            assert "backend:8000" not in page_r.text, f"Leaked internal hostname on {route}"

        print("[8/12] Bootstrapping admin & testing registration, login cookies, CSRF, refresh rotation...")
        _compose(
            project_name,
            env_file,
            compose_files,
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
                "admin-e2e@terratrace.test",
                "--full-name",
                "E2E Admin",
            ],
        )

        with httpx.Client(base_url=origin_url, timeout=30.0) as admin_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as owner_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as rev_c, \
             httpx.Client(base_url=origin_url, timeout=30.0) as out_c:

            # Register stakeholder, reviewer, outsider (all register as stakeholder)
            for em, pw, name in (
                ("owner-e2e@terratrace.test", owner_password, "E2E Owner"),
                ("reviewer-e2e@terratrace.test", reviewer_password, "E2E Reviewer"),
                ("outsider-e2e@terratrace.test", outsider_password, "E2E Outsider"),
            ):
                reg = admin_c.post(
                    "/api/v1/auth/register",
                    json={"email": em, "password": pw, "full_name": name},
                )
                assert reg.status_code == 201, reg.text
                assert reg.json()["role"] == "stakeholder"

            # Admin login via proxy -> verify cookies + CSRF
            adm_login = admin_c.post(
                "/api/v1/auth/login",
                json={"email": "admin-e2e@terratrace.test", "password": admin_password},
            )
            assert adm_login.status_code == 200
            adm_cookies = _extract_cookies(admin_c)
            assert "terratrace_access_token" in adm_cookies
            assert "terratrace_csrf_token" in adm_cookies
            # Verify refresh cookie was set with Path=/api/v1/auth
            set_cookie_headers = adm_login.headers.get_list("set-cookie")
            assert any("terratrace_refresh_token=" in h and "HttpOnly" in h for h in set_cookie_headers)

            # Mutating cookie request WITHOUT X-CSRF-Token must fail with 403
            no_csrf = admin_c.post("/api/v1/projects", json={"name": "NoCSRF", "project_type": "Test", "proponent": "Test", "location": "Test"})
            assert no_csrf.status_code == 403

            adm_csrf = adm_cookies["terratrace_csrf_token"]
            admin_c.headers.update({"X-CSRF-Token": adm_csrf})

            # Promote owner & reviewer via admin endpoints
            users = admin_c.get("/api/v1/admin/users").json()
            uid_by_email = {u["email"]: u["id"] for u in users}
            assert (
                admin_c.put(
                    f"/api/v1/admin/users/{uid_by_email['owner-e2e@terratrace.test']}/roles",
                    json={"roles": ["project_owner"]},
                ).status_code
                == 200
            )
            assert (
                admin_c.put(
                    f"/api/v1/admin/users/{uid_by_email['reviewer-e2e@terratrace.test']}/roles",
                    json={"roles": ["reviewer"]},
                ).status_code
                == 200
            )

            # Owner, Reviewer, Outsider login
            for cli, em, pw in (
                (owner_c, "owner-e2e@terratrace.test", owner_password),
                (rev_c, "reviewer-e2e@terratrace.test", reviewer_password),
                (out_c, "outsider-e2e@terratrace.test", outsider_password),
            ):
                lr = cli.post("/api/v1/auth/login", json={"email": em, "password": pw})
                assert lr.status_code == 200
                cli.headers.update({"X-CSRF-Token": lr.json()["csrf_token"]})

            # Test refresh-token rotation behind proxy on outsider client + Redis key check
            old_refresh_cookies = {
                c.name: c.value
                for c in out_c.cookies.jar
                if c.name in {"terratrace_refresh_token", "terratrace_csrf_token"}
            }
            ref_ok = out_c.post("/api/v1/auth/refresh")
            assert ref_ok.status_code == 200, ref_ok.text
            out_c.headers.update({"X-CSRF-Token": ref_ok.json()["csrf_token"]})
            assert out_c.get("/api/v1/auth/me").status_code == 200

            # Verify Redis recorded sliding-window rate-limit keys across workers
            redis_keys = _compose(
                project_name,
                env_file,
                compose_files,
                [
                    "exec",
                    "-T",
                    "-e",
                    f"REDISCLI_AUTH={redis_password}",
                    "redis",
                    "redis-cli",
                    "KEYS",
                    "terratrace:ratelimit:*",
                ],
            ).stdout.decode("utf-8")
            assert "terratrace:ratelimit:" in redis_keys

            print("[9/12] Running full project -> upload -> extract -> AI -> evidence -> accountability -> report workflow...")
            proj_res = owner_c.post(
                "/api/v1/projects",
                json={
                    "name": "E2E Mangrove Restoration",
                    "project_type": "Forestry",
                    "proponent": "GreenDelta Corp",
                    "location": "Pichavaram",
                    "state": "Tamil Nadu",
                },
            )
            assert proj_res.status_code == 201
            project_id = proj_res.json()["id"]

            # Assign reviewer to project
            assert (
                owner_c.post(
                    f"/api/v1/projects/{project_id}/members",
                    json={"email": "reviewer-e2e@terratrace.test", "project_role": "reviewer"},
                ).status_code
                == 201
            )

            # Upload commitment source & extract text
            ec_bytes = (
                b"ENVIRONMENTAL CLEARANCE CONDITIONS\n"
                b"1. GreenDelta Corp shall plant 5000 mangrove trees in Pichavaram by December 31, 2027.\n"
            )
            ec_up = owner_c.post(
                f"/api/v1/projects/{project_id}/documents",
                files={"file": ("ec_conditions.txt", ec_bytes, "text/plain")},
                data={"document_role": "commitment_source"},
            )
            assert ec_up.status_code == 201
            ec_doc_id = ec_up.json()["id"]
            assert owner_c.post(f"/api/v1/documents/{ec_doc_id}/extract").status_code == 200

            dl_doc = owner_c.get(f"/api/v1/documents/{ec_doc_id}/download")
            assert dl_doc.status_code == 200
            assert dl_doc.content == ec_bytes

            # Outsider isolation (403 on project, document, download)
            assert out_c.get(f"/api/v1/projects/{project_id}").status_code == 403
            assert out_c.get(f"/api/v1/documents/{ec_doc_id}/download").status_code == 403

            if not skip_ollama_inference:
                # AI Commitment Extraction with qwen3:4b
                c_run = owner_c.post(f"/api/v1/documents/{ec_doc_id}/commitments/extract")
                assert c_run.status_code == 202
                c_run_id = c_run.json()["id"]
                deadline = time.monotonic() + 240.0
                while time.monotonic() < deadline:
                    st = owner_c.get(
                        f"/api/v1/documents/{ec_doc_id}/commitment-extraction-runs/{c_run_id}"
                    ).json()
                    if st["status"] in {"completed", "failed"}:
                        assert st["status"] == "completed", st
                        print(f"    Commitment extraction completed via {st.get('model_name')} (candidates={st.get('candidate_count')})", flush=True)
                        break
                    time.sleep(2.0)
                else:
                    raise RuntimeError("Timed out waiting for commitment extraction inside Docker.")

                comms = owner_c.get(f"/api/v1/projects/{project_id}/commitments").json()
                assert len(comms) >= 1
                comm_id = comms[0]["id"]
                # Owner cannot self-review (403), reviewer approves (200)
                assert (
                    owner_c.post(
                        f"/api/v1/commitments/{comm_id}/review",
                        json={"decision": "approved"},
                    ).status_code
                    == 403
                )
                assert (
                    rev_c.post(
                        f"/api/v1/commitments/{comm_id}/review",
                        json={"decision": "approved", "comments": "Verified in E2E."},
                    ).status_code
                    == 200
                )

                # Evidence upload, text extract, AI evidence extract, verify, accountability analyze
                ev_bytes = (
                    b"QUARTERLY MONITORING REPORT (Q1 2026)\n"
                    b"Between January 1, 2026 and March 31, 2026, GreenDelta Corp planted 1400 mangrove trees in Pichavaram. Field verification confirmed survival counts.\n"
                )
                ev_up = owner_c.post(
                    f"/api/v1/projects/{project_id}/documents",
                    files={"file": ("monitoring_q1.txt", ev_bytes, "text/plain")},
                    data={
                        "document_role": "evidence_report",
                        "document_date": "2026-04-01",
                        "reporting_period_start": "2026-01-01",
                        "reporting_period_end": "2026-03-31",
                    },
                )
                assert ev_up.status_code == 201
                ev_doc_id = ev_up.json()["id"]
                assert owner_c.post(f"/api/v1/documents/{ev_doc_id}/extract").status_code == 200

                ev_run = owner_c.post(f"/api/v1/documents/{ev_doc_id}/evidence/extract")
                assert ev_run.status_code == 202
                ev_run_id = ev_run.json()["id"]
                deadline = time.monotonic() + 240.0
                while time.monotonic() < deadline:
                    st = owner_c.get(
                        f"/api/v1/documents/{ev_doc_id}/evidence-extraction-runs/{ev_run_id}"
                    ).json()
                    if st["status"] in {"completed", "failed"}:
                        assert st["status"] == "completed", st
                        print(f"    Evidence extraction completed via {st.get('model_name')} (candidates={st.get('candidate_count')})", flush=True)
                        break
                    time.sleep(2.0)
                else:
                    raise RuntimeError("Timed out waiting for evidence extraction inside Docker.")

                ev_items = owner_c.get(f"/api/v1/projects/{project_id}/evidence").json()
                assert len(ev_items) >= 1
                assert (
                    rev_c.post(
                        f"/api/v1/evidence/{ev_items[0]['id']}/review",
                        json={"decision": "approved"},
                    ).status_code
                    == 200
                )

                acc_run = owner_c.post(f"/api/v1/projects/{project_id}/accountability/analyze")
                assert acc_run.status_code == 202
                acc_run_id = acc_run.json()["id"]
                deadline = time.monotonic() + 240.0
                while time.monotonic() < deadline:
                    st = owner_c.get(
                        f"/api/v1/projects/{project_id}/accountability-runs/{acc_run_id}"
                    ).json()
                    if st["status"] in {"completed", "failed"}:
                        assert st["status"] == "completed", st
                        print(f"    Accountability analysis completed (matches={st.get('matches_created')}, findings={st.get('findings_created')})", flush=True)
                        break
                    time.sleep(2.0)
                else:
                    raise RuntimeError("Timed out waiting for accountability analysis inside Docker.")

            # Generate bilingual report & download PDF, CSV, JSON
            rep = owner_c.post(
                "/api/v1/reports",
                json={
                    "report_type": "project_accountability",
                    "project_id": project_id,
                    "language": "ta",
                    "include_ai_summary": False,
                },
            )
            assert rep.status_code == 202
            report_id = rep.json()["id"]
            deadline = time.monotonic() + 90.0
            while time.monotonic() < deadline:
                rst = owner_c.get(f"/api/v1/reports/{report_id}/status").json()
                if rst["status"] in {"completed", "failed"}:
                    assert rst["status"] == "completed", rst
                    break
                time.sleep(1.5)

            pdf_r = owner_c.get(f"/api/v1/reports/{report_id}/download/pdf")
            assert pdf_r.status_code == 200 and pdf_r.content.startswith(b"%PDF-") and len(pdf_r.content) > 1000
            rep_detail = owner_c.get(f"/api/v1/reports/{report_id}").json()
            print(f"    Tamil report generated: engine={rep_detail.get('pdf_renderer_engine')}, pages={rep_detail.get('pdf_page_count')}, bytes={len(pdf_r.content)}", flush=True)
            csv_r = owner_c.get(f"/api/v1/reports/{report_id}/download/csv")
            assert csv_r.status_code == 200 and csv_r.content.startswith(b"\xef\xbb\xbf")
            json_r = owner_c.get(f"/api/v1/reports/{report_id}/download/json")
            assert json_r.status_code == 200 and project_id in json_r.text

            # Outsider blocked from downloading report
            assert out_c.get(f"/api/v1/reports/{report_id}/download/pdf").status_code == 403

            # Logout revokes session
            assert out_c.post("/api/v1/auth/logout").status_code == 204
            assert out_c.get("/api/v1/auth/me").status_code == 401
            # Replay of old rotated refresh token must fail
            replay = httpx.post(
                f"{origin_url}/api/v1/auth/refresh",
                cookies=old_refresh_cookies,
                headers={"X-CSRF-Token": old_refresh_cookies["terratrace_csrf_token"]},
                timeout=10.0,
            )
            assert replay.status_code == 401

        print("[10/12] Restarting & recreating backend/frontend containers to verify DB + file persistence...")
        recreate_args = (
            ["up", "-d", "--no-deps", "--force-recreate", "backend", "frontend"]
            if skip_ollama_inference
            else ["up", "-d", "--force-recreate", "backend", "frontend"]
        )
        _compose(project_name, env_file, compose_files, recreate_args)
        _compose(project_name, env_file, compose_files, ["restart", "postgres", "redis", "proxy"])
        _wait_for_service_healthy(project_name, env_file, compose_files, "postgres")
        _wait_for_service_healthy(project_name, env_file, compose_files, "redis")
        _wait_for_service_healthy(project_name, env_file, compose_files, "backend")
        _wait_for_service_healthy(project_name, env_file, compose_files, "frontend")
        _wait_for_service_healthy(project_name, env_file, compose_files, "proxy")

        with httpx.Client(base_url=origin_url, timeout=30.0) as owner_after:
            lr = owner_after.post(
                "/api/v1/auth/login",
                json={"email": "owner-e2e@terratrace.test", "password": owner_password},
            )
            assert lr.status_code == 200
            assert owner_after.get(f"/api/v1/projects/{project_id}").status_code == 200
            assert owner_after.get(f"/api/v1/documents/{ec_doc_id}/download").content == ec_bytes
            assert owner_after.get(f"/api/v1/reports/{report_id}/download/pdf").content.startswith(b"%PDF-")

        print("[11/12] Running PostgreSQL backup, verification, and isolated database restore...")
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
        # Note: ops.py uses default Compose project name unless COMPOSE_PROJECT_NAME is set
        dumps = list(backup_dir.glob("*.dump"))
        assert len(dumps) == 1, f"Expected 1 dump in {backup_dir}, got {dumps}"
        dump_file = dumps[0]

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
                str(dump_file),
                "--target-db",
                "terratrace_restore_verify",
            ]
        )
        restored_counts = _compose(
            project_name,
            env_file,
            compose_files,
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
                "terratrace_restore_verify",
                "-c",
                "SELECT (SELECT count(*) FROM projects), (SELECT count(*) FROM documents), (SELECT count(*) FROM reports);",
            ],
        ).stdout.decode("utf-8").strip()
        assert restored_counts == "1|2|1" or restored_counts.startswith("1|"), (
            f"Unexpected restored counts: {restored_counts}"
        )

        print("[12/12] Verifying production HTTPS Compose overlay (301 redirect, TLS, HSTS, Secure cookies)...")
        # Verify production backend container refuses weak SECRET_KEY
        weak_check = _run(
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
        assert weak_check.returncode != 0, "Production backend container accepted weak SECRET_KEY!"

        openssl_bin = shutil.which("openssl") or r"C:\Program Files\Git\usr\bin\openssl.exe"
        if Path(openssl_bin).is_file():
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
        else:
            _run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "-v",
                    f"{certs_dir.as_posix()}:/certs",
                    "python:3.12-slim-bookworm",
                    "sh",
                    "-c",
                    "apt-get update >/dev/null && apt-get install -y -qq openssl >/dev/null && openssl req -x509 -nodes -newkey rsa:2048 -days 7 -keyout /certs/privkey.pem -out /certs/fullchain.pem -subj /CN=localhost",
                ]
            )

        if skip_ollama_inference:
            _compose(project_name, env_file, prod_compose_files, ["up", "-d", "--no-deps", "backend"])
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "backend")
            _compose(project_name, env_file, prod_compose_files, ["up", "-d", "--no-deps", "frontend"])
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "frontend")
            _compose(project_name, env_file, prod_compose_files, ["up", "-d", "--no-deps", "proxy"])
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "proxy")
        else:
            _compose(project_name, env_file, prod_compose_files, ["up", "-d", "backend", "frontend", "proxy"])
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "backend")
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "frontend")
            _wait_for_service_healthy(project_name, env_file, prod_compose_files, "proxy")

        redir = httpx.get(f"http://127.0.0.1:{http_port}/login", follow_redirects=False, timeout=10.0)
        assert redir.status_code == 301, f"Expected 301 redirect, got {redir.status_code}"
        assert redir.headers.get("location", "").startswith(f"https://127.0.0.1:{https_port}/login")

        https_health = httpx.get(
            f"https://127.0.0.1:{https_port}/api/v1/health/ready",
            verify=False,
            timeout=10.0,
        )
        assert https_health.status_code == 200
        hsts_headers = https_health.headers.get_list("strict-transport-security")
        assert len(hsts_headers) == 1, f"Expected exactly 1 HSTS header, got: {hsts_headers}"

        docs_blocked = httpx.get(
            f"https://127.0.0.1:{https_port}/docs",
            verify=False,
            timeout=10.0,
        )
        assert docs_blocked.status_code == 404

        with httpx.Client(
            base_url=f"https://localhost:{https_port}",
            verify=False,
            timeout=15.0,
        ) as tls_cli:
            tls_login = tls_cli.post(
                "/api/v1/auth/login",
                json={"email": "owner-e2e@terratrace.test", "password": owner_password},
            )
            assert tls_login.status_code == 200
            tls_cookies = tls_login.headers.get_list("set-cookie")
            assert all("Secure" in h for h in tls_cookies), f"Expected Secure flag on TLS cookies: {tls_cookies}"

        print("ALL DOCKER E2E VERIFICATION CHECKS PASSED!")
    finally:
        print("Tearing down isolated E2E Compose project...")
        _compose(project_name, env_file, prod_compose_files, ["down", "-v", "--remove-orphans"], check=False)
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--skip-ollama-inference", action="store_true")
    parsed = parser.parse_args()
    verify_deployment(skip_ollama_inference=parsed.skip_ollama_inference)
