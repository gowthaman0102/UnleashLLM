"""Deployment configuration, readiness, Redis rate limiting, SMTP, and Compose asset tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from email import message_from_string
from email.policy import default as default_email_policy
import logging
from pathlib import Path
import re
import socket
import threading
from uuid import uuid4

from fastapi import HTTPException, Response
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError

from app.ai.base import LLMHealthStatus
from app.ai.ollama_client import OllamaClient
from app.api.v1 import health as health_module
from app.core.config import ROOT_DIR, Settings, settings
from app.core.rate_limiter import AdaptiveRateLimiter, RedisSlidingWindowRateLimiter
from app.db.session import SessionLocal
from app.main import app
from app.models.auth import AuthAuditEvent
from app.models.commitment import CommitmentExtractionRun
from app.models.user import User
from app.schemas.project import ProjectCreate
from app.services import commitment_job_manager
from app.services.document_service import upload_document
from app.services.email_service import clear_memory_outbox, get_memory_outbox
from app.services.project_service import create_project, delete_project
from tests.auth_helpers import create_test_auth_user
from tests.test_extraction import upload_file


def test_production_settings_validators_and_ollama_host_allowlist() -> None:
    # Placeholder secrets must be rejected in production
    for bad_secret in (
        "change-me",
        "replace-with-at-least-32-random-characters-in-production",
        "CHANGE_ME_GENERATE_AT_LEAST_32_RANDOM_CHARS",
        "short-key",
    ):
        with pytest.raises(ValidationError):
            Settings(
                _env_file=None,
                APP_ENV="production",
                SECRET_KEY=bad_secret,
                COOKIE_SECURE=True,
                BACKEND_CORS_ORIGINS="https://terratrace.example.org",
            )

    # Disallow memory email test backend in production
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            SECRET_KEY="P" * 40,
            COOKIE_SECURE=True,
            BACKEND_CORS_ORIGINS="https://terratrace.example.org",
            EMAIL_DELIVERY_MODE="memory",
        )

    # Require HTTPS FRONTEND_BASE_URL when SMTP is active in production
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            SECRET_KEY="P" * 40,
            COOKIE_SECURE=True,
            BACKEND_CORS_ORIGINS="https://terratrace.example.org",
            EMAIL_DELIVERY_MODE="smtp",
            SMTP_HOST="smtp.example.org",
            SMTP_FROM_EMAIL="no-reply@terratrace.example.org",
            FRONTEND_BASE_URL="http://terratrace.example.org",
        )

    # Require Redis credentials in production when REDIS_URL is set
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            APP_ENV="production",
            SECRET_KEY="P" * 40,
            COOKIE_SECURE=True,
            BACKEND_CORS_ORIGINS="https://terratrace.example.org",
            REDIS_URL="redis://redis:6379/0",
        )

    # Mutual exclusion for STARTTLS vs implicit SSL
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            SMTP_USE_TLS=True,
            SMTP_USE_SSL=True,
        )

    # Internal Docker service host `ollama` is permitted while public cloud URLs remain blocked
    docker_cfg = Settings(
        _env_file=None,
        APP_ENV="production",
        SECRET_KEY="P" * 40,
        COOKIE_SECURE=True,
        BACKEND_CORS_ORIGINS="https://terratrace.example.org",
        FRONTEND_BASE_URL="https://terratrace.example.org",
        REDIS_URL="redis://:secretredis@redis:6379/0",
        RATE_LIMIT_BACKEND="redis",
        OLLAMA_BASE_URL="http://ollama:11434",
        EMAIL_DELIVERY_MODE="smtp",
        SMTP_HOST="smtp.example.org",
        SMTP_FROM_EMAIL="no-reply@terratrace.example.org",
    )
    assert docker_cfg.ollama_base_url == "http://ollama:11434"
    client = OllamaClient(base_url="http://ollama:11434")
    assert client.model_name == settings.ollama_model

    with pytest.raises(ValidationError):
        Settings(_env_file=None, OLLAMA_BASE_URL="https://evil.example.org:11434")

    # Component env vars synthesize DATABASE_URL and REDIS_URL safely (URL-encoding specials)
    # so `docker compose exec backend python -m app.cli ...` works without entrypoint wrapper.
    component_cfg = Settings(
        _env_file=None,
        POSTGRES_HOST="postgres",
        POSTGRES_PORT=5432,
        POSTGRES_DB="terratrace_db",
        POSTGRES_USER="terratrace",
        POSTGRES_PASSWORD="p@ss/w:ord+1",
        REDIS_HOST="redis",
        REDIS_PORT=6379,
        REDIS_DB=1,
        REDIS_PASSWORD="r#d!s/pw",
        RATE_LIMIT_BACKEND="redis",
    )
    assert (
        component_cfg.database_url
        == "postgresql+psycopg://terratrace:p%40ss%2Fw%3Aord%2B1@postgres:5432/terratrace_db"
    )
    assert component_cfg.redis_url == "redis://:r%23d%21s%2Fpw@redis:6379/1"


def test_readiness_endpoint_reports_dependencies_and_graceful_ollama_offline(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "report_dir", str(tmp_path / "reports"))
    monkeypatch.setattr(settings, "extraction_temp_dir", str(tmp_path / "temp"))

    class OfflineOllama:
        def check_health(self) -> LLMHealthStatus:
            return LLMHealthStatus(
                status="unavailable",
                provider="ollama",
                configured_model="qwen3:4b",
                model_available=False,
                available_models=[],
                detail="Ollama offline.",
            )

    monkeypatch.setattr(health_module, "test_database_connection", lambda: None)
    monkeypatch.setattr(health_module, "get_llm_provider", lambda: OfflineOllama())
    monkeypatch.setattr(
        health_module.auth_rate_limiter,
        "check_health",
        lambda: {
            "configured": False,
            "status": "disabled",
            "backend": "memory",
            "detail": "In-process memory rate limiting active.",
        },
    )

    resp = Response()
    body = health_module.readiness(resp)
    assert resp.status_code == 200
    assert body["status"] == "ready"
    assert body["checks"]["database"]["status"] == "healthy"
    assert body["checks"]["storage"]["status"] == "healthy"
    assert body["checks"]["llm"]["status"] == "unavailable"

    # Database failure triggers 503 not_ready without leaking connection strings
    def fail_db() -> None:
        raise SQLAlchemyError("postgresql+psycopg://user:secretpw@postgres:5432/db")

    monkeypatch.setattr(health_module, "test_database_connection", fail_db)
    err_resp = Response()
    err_body = health_module.readiness(err_resp)
    assert err_resp.status_code == 503
    assert err_body["status"] == "not_ready"
    assert "secretpw" not in str(err_body)


def test_redis_sliding_window_rate_limiter_and_adaptive_fallback(monkeypatch) -> None:
    class FakeRedisClient:
        def __init__(self) -> None:
            self.calls = 0

        def register_script(self, _lua: str):
            def _eval(*, keys: list[str], args: list[object]):
                self.calls += 1
                limit = int(args[2])
                if self.calls > limit:
                    return [0, 42]
                return [1, 0]

            return _eval

        def ping(self) -> bool:
            return True

        def scan_iter(self, **_kwargs):
            return []

    limiter = RedisSlidingWindowRateLimiter(FakeRedisClient())  # type: ignore[arg-type]
    limiter.check_and_record("ip:1", limit=2, window_seconds=60)
    limiter.check_and_record("ip:1", limit=2, window_seconds=60)
    with pytest.raises(HTTPException) as exc_info:
        limiter.check_and_record("ip:1", limit=2, window_seconds=60)
    assert exc_info.value.status_code == 429
    assert exc_info.value.headers == {"Retry-After": "42"}

    # Adaptive fallback when Redis fails
    class BrokenRedisLimiter:
        def check_and_record(self, *_args, **_kwargs) -> None:
            raise RedisError("connection refused")

        def ping(self) -> bool:
            raise RedisError("connection refused")

        def reset(self) -> None:
            pass

    adaptive = AdaptiveRateLimiter()
    monkeypatch.setattr(settings, "rate_limit_backend", "redis")
    monkeypatch.setattr(settings, "redis_url", "redis://:secret@redis:6379/0")
    monkeypatch.setattr(adaptive, "_get_redis_limiter", lambda: BrokenRedisLimiter())

    monkeypatch.setattr(settings, "rate_limit_fail_closed", False)
    adaptive.check_and_record("login:fallback", limit=2, window_seconds=60)
    adaptive.check_and_record("login:fallback", limit=2, window_seconds=60)
    with pytest.raises(HTTPException) as mem_exc:
        adaptive.check_and_record("login:fallback", limit=2, window_seconds=60)
    assert mem_exc.value.status_code == 429

    monkeypatch.setattr(settings, "rate_limit_fail_closed", True)
    with pytest.raises(HTTPException) as closed_exc:
        adaptive.check_and_record("login:closed", limit=2, window_seconds=60)
    assert closed_exc.value.status_code == 503


class _LocalTestSMTPServer:
    """Minimal controlled SMTP sink for automated password-reset email tests."""

    def __init__(self) -> None:
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.bind(("127.0.0.1", 0))
        self._sock.listen(5)
        self._sock.settimeout(0.5)
        self.port = int(self._sock.getsockname()[1])
        self.messages: list[str] = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> "_LocalTestSMTPServer":
        self._thread.start()
        return self

    def __exit__(self, *_args) -> None:
        self._stop.set()
        self._sock.close()
        self._thread.join(timeout=3)

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with conn:
                conn.settimeout(2.0)
                conn.sendall(b"220 127.0.0.1 TerraTrace Test SMTP Ready\r\n")
                buffer = b""
                in_data = False
                data_lines: list[bytes] = []
                while True:
                    chunk = conn.recv(4096)
                    if not chunk:
                        break
                    buffer += chunk
                    while b"\r\n" in buffer:
                        line, buffer = buffer.split(b"\r\n", 1)
                        if in_data:
                            if line == b".":
                                in_data = False
                                self.messages.append(
                                    b"\r\n".join(data_lines).decode(
                                        "utf-8", errors="replace"
                                    )
                                )
                                data_lines.clear()
                                conn.sendall(b"250 2.0.0 Queued\r\n")
                            else:
                                data_lines.append(line)
                            continue
                        upper = line.upper()
                        if upper.startswith((b"EHLO", b"HELO")):
                            conn.sendall(b"250-localhost\r\n250 SIZE 10485760\r\n")
                        elif upper.startswith((b"MAIL FROM:", b"RCPT TO:")):
                            conn.sendall(b"250 2.1.0 Ok\r\n")
                        elif upper == b"DATA":
                            in_data = True
                            conn.sendall(b"354 End data with <CR><LF>.<CR><LF>\r\n")
                        elif upper == b"QUIT":
                            conn.sendall(b"221 2.0.0 Bye\r\n")
                            return
                        else:
                            conn.sendall(b"250 Ok\r\n")


def test_password_reset_memory_and_controlled_smtp_delivery_never_logs_tokens(
    monkeypatch, caplog
) -> None:
    clear_memory_outbox()
    email = f"smtp-user-{uuid4().hex[:8]}@terratrace.test"
    caplog.set_level(logging.INFO)

    with SessionLocal() as db:
        auth_user = create_test_auth_user(db, role="stakeholder", email=email)
        try:
            with TestClient(app) as client:
                # 1. Memory test outbox mode
                monkeypatch.setattr(settings, "email_delivery_mode", "memory")
                monkeypatch.setattr(
                    settings, "frontend_base_url", "https://app.terratrace.test"
                )
                r1 = client.post(
                    "/api/v1/auth/forgot-password",
                    json={"email": email},
                )
                assert r1.status_code == 202

                # Non-existing email returns identical 202 without queueing mail
                r_missing = client.post(
                    "/api/v1/auth/forgot-password",
                    json={"email": f"missing-{uuid4().hex[:6]}@terratrace.test"},
                )
                assert r_missing.status_code == 202
                assert r_missing.json() == r1.json()

                outbox = get_memory_outbox()
                assert len(outbox) == 1
                assert outbox[0].recipient == email
                match_mem = re.search(r"token=([A-Za-z0-9_-]+)", outbox[0].reset_url)
                assert match_mem is not None
                mem_token = match_mem.group(1)

                # Reset token must never appear in application logs
                combined_logs = "\n".join(rec.getMessage() for rec in caplog.records)
                assert mem_token not in combined_logs

                # 2. Controlled local test SMTP transport mode
                with _LocalTestSMTPServer() as smtp_srv:
                    monkeypatch.setattr(settings, "email_delivery_mode", "smtp")
                    monkeypatch.setattr(settings, "smtp_host", "127.0.0.1")
                    monkeypatch.setattr(settings, "smtp_port", smtp_srv.port)
                    monkeypatch.setattr(settings, "smtp_use_tls", False)
                    monkeypatch.setattr(settings, "smtp_use_ssl", False)
                    monkeypatch.setattr(settings, "smtp_username", None)
                    monkeypatch.setattr(settings, "smtp_password", None)

                    r2 = client.post(
                        "/api/v1/auth/forgot-password",
                        json={"email": email},
                    )
                    assert r2.status_code == 202
                    assert len(smtp_srv.messages) == 1
                    raw_email = smtp_srv.messages[0]
                    parsed_email = message_from_string(
                        raw_email, policy=default_email_policy
                    )
                    decoded_body = parsed_email.get_content()
                    assert email in str(parsed_email["To"])
                    assert (
                        "https://app.terratrace.test/reset-password?token="
                        in decoded_body
                    )

                    match_smtp = re.search(r"token=([A-Za-z0-9_-]+)", decoded_body)
                    assert match_smtp is not None
                    smtp_token = match_smtp.group(1)
                    assert smtp_token != mem_token

                    # Reset token delivered by SMTP must also never appear in logs
                    combined_logs_after = "\n".join(
                        rec.getMessage() for rec in caplog.records
                    )
                    assert smtp_token not in combined_logs_after

                    # Complete reset using the SMTP-delivered single-use token
                    reset_resp = client.post(
                        "/api/v1/auth/reset-password",
                        json={
                            "token": smtp_token,
                            "new_password": "NewStrong!2026Password",
                        },
                    )
                    assert reset_resp.status_code == 204
        finally:
            clear_memory_outbox()
            db.query(AuthAuditEvent).filter(
                (AuthAuditEvent.user_id == auth_user.user_id)
                | (AuthAuditEvent.target_email == email)
            ).delete(synchronize_session=False)
            user_row = db.get(User, auth_user.user_id)
            if user_row is not None:
                db.delete(user_row)
            db.commit()


def test_multiworker_startup_recovery_preserves_recent_sibling_jobs(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    monkeypatch.setattr(settings, "uvicorn_workers", 2)

    with SessionLocal() as db:
        project = create_project(
            db,
            ProjectCreate(
                name="Multiworker Safety Test",
                project_type="Synthetic",
                proponent="Synthetic",
                location="Synthetic",
            ),
        )
        try:
            doc = upload_document(
                db,
                project.id,
                upload_file("mw.txt", b"Plant 100 trees.", "text/plain"),
                b"Plant 100 trees.",
            )
            recent_sibling = CommitmentExtractionRun(
                document_id=doc.id,
                status="processing",
                trigger_type="manual",
                model_name="qwen3:4b",
                prompt_version="v1",
                schema_version="v1",
                started_at=datetime.now(UTC) - timedelta(seconds=5),
                worker_instance_id="live-sibling-worker",
            )
            db.add(recent_sibling)
            db.commit()

            recovered = commitment_job_manager.recover_orphaned_commitment_runs()
            db.expire_all()
            persisted = db.get(CommitmentExtractionRun, recent_sibling.id)
            assert persisted is not None
            assert persisted.status == "processing"
            assert recovered == 0

            # Clean up before checking old stale run recovery
            persisted.started_at = datetime.now(UTC) - timedelta(minutes=15)
            db.commit()
            recovered_old = commitment_job_manager.recover_orphaned_commitment_runs()
            db.expire_all()
            persisted_after = db.get(CommitmentExtractionRun, recent_sibling.id)
            assert persisted_after is not None
            assert persisted_after.status == "failed"
            assert recovered_old >= 1
        finally:
            delete_project(db, project.id)
            for p in tmp_path.glob("*"):
                if p.is_file():
                    p.unlink()


def test_deployment_files_have_required_hardening_and_no_embedded_secrets() -> None:
    required_files = [
        ROOT_DIR / ".dockerignore",
        ROOT_DIR / "docker" / "backend.Dockerfile",
        ROOT_DIR / "docker" / "backend-entrypoint.sh",
        ROOT_DIR / "docker" / "frontend.Dockerfile",
        ROOT_DIR / "docker" / "nginx" / "dev.conf.template",
        ROOT_DIR / "docker" / "nginx" / "prod.conf.template",
        ROOT_DIR / "docker" / "nginx" / "snippets" / "proxy_common.conf",
        ROOT_DIR / "docker-compose.yml",
        ROOT_DIR / "docker-compose.prod.yml",
        ROOT_DIR / "docker-compose.gpu.yml",
        ROOT_DIR / ".env.example",
        ROOT_DIR / ".env.docker.example",
        ROOT_DIR / ".env.production.example",
        ROOT_DIR / "scripts" / "backup-postgres.sh",
        ROOT_DIR / "scripts" / "restore-postgres.sh",
        ROOT_DIR / "scripts" / "ollama-pull.sh",
        ROOT_DIR / "scripts" / "ops.py",
    ]
    for path in required_files:
        assert path.is_file(), f"Missing deployment file: {path}"

    backend_df = (ROOT_DIR / "docker" / "backend.Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "USER terratrace" in backend_df
    assert "requirements.prod.txt" in backend_df
    assert "HEALTHCHECK" in backend_df

    frontend_df = (ROOT_DIR / "docker" / "frontend.Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "USER nextjs" in frontend_df
    assert "standalone" in frontend_df
    assert "HEALTHCHECK" in frontend_df

    compose = (ROOT_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    assert "/var/lib/postgresql" in compose
    assert "requirepass" in compose
    assert "service_healthy" in compose
    assert "internal: true" in compose
    assert "postgres://terratrace:" not in compose

    prod_compose = (ROOT_DIR / "docker-compose.prod.yml").read_text(encoding="utf-8")
    assert "APP_ENV: production" in prod_compose
    assert 'COOKIE_SECURE: "true"' in prod_compose
    assert "prod.conf.template" in prod_compose

    prod_nginx = (ROOT_DIR / "docker" / "nginx" / "prod.conf.template").read_text(
        encoding="utf-8"
    )
    assert "return 301 https://" in prod_nginx
    assert "TLSv1.2 TLSv1.3" in prod_nginx
    assert "Strict-Transport-Security" in prod_nginx
