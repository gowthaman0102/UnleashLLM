# TerraTrace AI — Deployment & Operations Guide

This guide documents reproducible local, staging, and production deployment of **TerraTrace AI `v1.0.0`** using Docker Compose, Nginx, PostgreSQL 18, Redis 8, Ollama (`qwen3:4b`), FastAPI, and Next.js 16.5.3.

> **Important:** TerraTrace AI is an evidence-assessment and environmental accountability platform requiring source traceability and human review. Production deployment requires valid TLS certificates, strong generated secrets, SMTP credentials, and operational monitoring/backups outside this repository. See [RELEASE_NOTES.md](RELEASE_NOTES.md) for the complete `v1.0.0` verification status and limitations.

---

## 1. Architecture Overview

```text
                        ┌────────────────────────────────────┐
  Public HTTP/HTTPS ───▶│        Nginx Reverse Proxy         │
   (80 -> 301 -> 443)   │  TLS termination · body/timeout    │
                        │  single public entry point         │
                        └────────┬─────────────────┬─────────┘
                                 │ /api/*          │ /*
                                 ▼                 ▼
                    ┌──────────────────┐  ┌──────────────────┐
                    │  FastAPI Backend │  │ Next.js Frontend │
                    │  (non-root 10001)│  │  (standalone)    │
                    │  uvicorn workers │  │  (non-root 10001)│
                    └─┬──────┬───────┬─┘  └──────────────────┘
                      │      │       │
        terratrace_data      │       │ terratrace_app (private)
         (internal: true)    │       ▼
         ┌──────────────┐    │  ┌──────────────────┐
         │ PostgreSQL18 │    │  │  Ollama (qwen3)  │
         │ (persistent) │    │  │  CPU or opt GPU  │
         └──────────────┘    │  │  (persistent)    │
         ┌──────────────┐    │  └──────────────────┘
         │   Redis 8    │◀───┘
         │ auth + AOF   │
         └──────────────┘
```

### Network & Persistence Isolation

- **`terratrace_data` (`internal: true`):** Contains PostgreSQL 18 and Redis 8. Neither service publishes ports to the host or has outbound internet access.
- **`terratrace_app`:** Connects Nginx, Next.js frontend, FastAPI backend, and Ollama. Ollama does not publish port `11434` publicly.
- **Named persistent volumes:**
  - `postgres_data` → `/var/lib/postgresql` (PostgreSQL 18 Alpine `PGDATA` layout)
  - `redis_data` → `/data` (Redis AOF persistence)
  - `ollama_models` → `/root/.ollama` (persisted across container restarts; models are not re-downloaded on restart)
  - `app_uploads` → `/app/storage/uploads` (owned by UID/GID `10001`)
  - `app_reports` → `/app/storage/reports` (owned by UID/GID `10001`)
  - `app_extraction_temp` → `/app/storage/extraction-temp` (owned by UID/GID `10001`)

Internal storage directories are never mounted into `frontend/public` or served by Nginx static routes. All document and report downloads pass through authenticated, project-isolated FastAPI endpoints with path-traversal protection and SHA-256 verification.

### Container Images & Security Posture

- `postgres:18-alpine` — PostgreSQL 18 database
- `redis:8.4.10-alpine` — authenticated Redis for distributed sliding-window rate limiting
- `ollama/ollama:0.40.26` — pinned Ollama server (`qwen3:4b` default model)
- `nginx:alpine-slim` — single public reverse proxy
- `terratrace-backend:local` (`python:3.12-slim-bookworm`, multi-stage, `requirements.prod.txt` only, `USER terratrace` UID `10001`, `fonts-lohit-taml` + `fonts-dejavu-core` for Tamil/English PDF fallback rendering)
- `terratrace-frontend:local` (`node:24-alpine`, multi-stage, Next.js `output: "standalone"`, `USER nextjs` UID `10001`)
- Production Compose overlay (`docker-compose.prod.yml`) enforces `APP_ENV=production`, `COOKIE_SECURE=true`, `RATE_LIMIT_BACKEND=redis`, `cap_drop: [ALL]`, `no-new-privileges:true`, HTTP→HTTPS `301` redirect, TLS 1.2/1.3, HSTS, and blocks `/docs`, `/redoc`, and `/openapi.json`.

---

## 2. Prerequisites

- Docker Engine 24+ (or Docker Desktop with Compose v2/v5+)
- 8 GB+ RAM recommended (12–16 GB+ when running local `qwen3:4b` inference alongside app services)
- 15 GB+ free disk space (images + `qwen3:4b` ~2.5 GB + PostgreSQL + uploads/reports)
- Optional: NVIDIA Container Toolkit if enabling GPU acceleration (`docker-compose.gpu.yml`)
- Optional: `openssl` (for generating random secrets and self-signed staging certificates)

---

## 3. Environment Configuration

Never commit `.env`, `.env.docker`, `.env.production`, TLS private keys, dumps, or uploaded documents.

| Template | Purpose |
| --- | --- |
| `.env.example` | Host-local non-Docker development (`uvicorn` + `next dev`) |
| `.env.docker.example` | Local/staging Docker Compose stack (`http://localhost:8080`) |
| `.env.production.example` | Production HTTPS Docker Compose overlay (`https://<domain>`) |
| `frontend/.env.example` | Frontend standalone dev (`http://localhost:8000`) or empty for reverse-proxy same-origin |

### Generating Strong Secrets

```bash
# SECRET_KEY (64 hex chars / 256-bit)
openssl rand -hex 32

# POSTGRES_PASSWORD / REDIS_PASSWORD (48 hex chars)
openssl rand -hex 24
```

### Mandatory Production Validators (`APP_ENV=production`)

FastAPI fails fast at startup when any of the following hold:

- `SECRET_KEY` is blank, shorter than 32 characters, or uses a placeholder (`change-me`, `replace-with-*`, `CHANGE_ME_*`).
- `COOKIE_SECURE` is `false`.
- `BACKEND_CORS_ORIGINS` is empty or contains `*`.
- `EMAIL_DELIVERY_MODE` is `memory` (test-only mode).
- `EMAIL_DELIVERY_MODE=smtp` while `FRONTEND_BASE_URL` does not start with `https://`.
- `REDIS_URL` is configured without authentication credentials.
- `OLLAMA_BASE_URL` hostname is not listed in `OLLAMA_ALLOWED_HOSTS`.
- Both `SMTP_USE_TLS=true` and `SMTP_USE_SSL=true` are enabled simultaneously.

### Same-Origin Reverse Proxy Routing (`NEXT_PUBLIC_API_BASE_URL`)

When serving behind Nginx, build the frontend with `NEXT_PUBLIC_API_BASE_URL=""` (the default in `docker-compose.yml`). In production browser builds, `getApiBaseUrl()` resolves to `""`, so all API fetches and document/report download links use same-origin relative `/api/v1/...` paths. Internal Docker hostnames (`backend:8000`, `postgres`, `redis`, `ollama`) are never leaked into browser bundles, and HTTP-only SameSite session cookies plus `X-CSRF-Token` work natively without cross-site cookie pitfalls.

---

## 4. Development / Staging Docker Setup

```bash
cp .env.docker.example .env.docker
# Edit .env.docker and replace all CHANGE_ME_* values with strong generated secrets.

# 1. Build application images
docker compose --env-file .env.docker build

# 2. Start PostgreSQL and Redis and wait until healthy
docker compose --env-file .env.docker up -d postgres redis

# 3. Run Alembic migrations explicitly (single one-shot container, never concurrent workers)
docker compose --env-file .env.docker --profile ops run --rm migrate

# 4. Start Ollama, backend, frontend, and Nginx reverse proxy
docker compose --env-file .env.docker up -d ollama backend frontend proxy

# 5. Check service status and health
docker compose --env-file .env.docker ps
curl -fsS http://localhost:8080/api/v1/health/ready
```

Open `http://localhost:8080`.

---

## 5. Production HTTPS Deployment

```bash
cp .env.production.example .env.production
# Edit .env.production:
#   - Set SERVER_NAME, BACKEND_CORS_ORIGINS, FRONTEND_BASE_URL to your HTTPS domain.
#   - Replace SECRET_KEY, POSTGRES_PASSWORD, REDIS_PASSWORD.
#   - Configure real SMTP relay credentials (EMAIL_DELIVERY_MODE=smtp).
#   - Point TLS_CERTS_DIR to directory containing fullchain.pem and privkey.pem.
```

### HTTPS Certificates

- **Production:** Obtain CA-signed certificates (e.g., Let's Encrypt / Certbot using the configured `/.well-known/acme-challenge/` location in `prod.conf.template`, or your organization's TLS PKI). Place `fullchain.pem` and `privkey.pem` inside `TLS_CERTS_DIR` (`./docker/nginx/certs` by default, ignored by `.gitignore`).
- **Staging / local TLS verification only:**

```bash
./scripts/generate-self-signed-cert.sh localhost
```

### Start Production Stack

```bash
# Build images
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml build

# Start core data services
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d postgres redis

# Apply database migrations explicitly
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml --profile ops run --rm migrate

# Start application stack
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d ollama backend frontend proxy
```

### Optional NVIDIA GPU Support

CPU inference is enabled by default for portability. On hosts with NVIDIA GPUs and the NVIDIA Container Toolkit installed, append `-f docker-compose.gpu.yml`:

```bash
docker compose --env-file .env.production \
  -f docker-compose.yml \
  -f docker-compose.prod.yml \
  -f docker-compose.gpu.yml up -d ollama backend frontend proxy
```

### Upstream Load Balancers / CDNs

`docker/nginx/snippets/proxy_common.conf` sets `X-Forwarded-For $remote_addr` so clients cannot spoof client IPs to bypass rate limiting when Nginx is the edge proxy. If placing Nginx behind a trusted cloud load balancer or CDN, configure Nginx `set_real_ip_from` and `real_ip_header` strictly for those trusted upstream CIDRs.

---

## 6. Database Migrations & Rollback Guidance

Migrations run **only** through the explicit one-shot `migrate` service (`profiles: ["ops"]`), never automatically inside multi-worker Uvicorn startup:

```bash
# Inspect current revision
docker compose --env-file .env.docker --profile ops run --rm --no-deps migrate alembic current

# Apply pending migrations
docker compose --env-file .env.docker --profile ops run --rm migrate

# Inspect migration history
docker compose --env-file .env.docker --profile ops run --rm --no-deps migrate alembic history --verbose

# Rollback one revision (ALWAYS take a verified backup first!)
docker compose --env-file .env.docker --profile ops run --rm --no-deps migrate alembic downgrade -1
```

**Rollback safety:**
1. Always create and verify a PostgreSQL dump before running schema upgrades or downgrades.
2. Never run `alembic downgrade base` or drop tables against a production database.
3. Verify schema revision, row counts, and `/api/v1/health/ready` after any migration change.

---

## 7. Administrator Bootstrap

No default administrator password is hardcoded anywhere. Create or promote the initial administrator safely via CLI:

```bash
docker compose --env-file .env.docker exec backend \
  python -m app.cli create-admin --email admin@example.org --full-name "Platform Administrator"
```

The CLI prompts interactively for the password (or reads `ADMIN_BOOTSTRAP_PASSWORD` when supplied temporarily via `-e` in automated scripts) and validates complexity rules (`PASSWORD_MIN_LENGTH`, upper/lower/digit/symbol). Unset any temporary environment variable immediately after bootstrap.

---

## 8. Ollama Model Setup (`qwen3:4b`)

The backend defaults to `qwen3:4b` and never silently substitutes another model. Models live inside the named `ollama_models` volume and persist across restarts.

```bash
# Explicit pull via helper script
./scripts/ollama-pull.sh qwen3:4b

# Or directly via Docker Compose
docker compose --env-file .env.docker exec ollama ollama pull qwen3:4b
docker compose --env-file .env.docker exec ollama ollama list

# Check backend-reported LLM status
curl -fsS http://localhost:8080/api/v1/health/llm
```

**Graceful degradation:** If Ollama is unavailable or the model is not yet pulled, `/api/v1/health/ready` remains `200` (`ready`) for core non-AI features while reporting `checks.llm.status` as `"unavailable"` or `"model_unavailable"`. `/api/v1/health/llm` returns `503`. Report generation falls back to deterministic English/Tamil summaries when `include_ai_summary=true` cannot reach Ollama. Prompt-injection delimiters, structured JSON schema validation, verbatim provenance verification, and human review requirements remain active.

---

## 9. SMTP Password-Reset Email Setup

Password-reset delivery uses `backend/app/services/email_service.py`:

- `EMAIL_DELIVERY_MODE=disabled` (default in local/dev): skips outbound mail safely without logging tokens. Administrators may still issue out-of-band single-use recovery tokens via `POST /api/v1/admin/users/{id}/password-reset-token`.
- `EMAIL_DELIVERY_MODE=smtp`: sends TLS (`SMTP_USE_TLS=true`, port `587`) or implicit SSL (`SMTP_USE_SSL=true`, port `465`) emails using `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, and `FRONTEND_BASE_URL` (must be `https://` in production).
- `EMAIL_DELIVERY_MODE=memory`: automated tests only (rejected in production).

Reset tokens, reset URLs, and SMTP passwords are never written to logs. The `/api/v1/auth/forgot-password` endpoint always returns a non-enumerating `202 Accepted`.

---

## 10. Rate Limiting (Single-Worker vs Multi-Worker Redis)

- Local non-Docker single-worker dev uses the bounded in-process `SlidingWindowRateLimiter`.
- Docker Compose and production multi-worker (`UVICORN_WORKERS>=2`) deployments use `RedisSlidingWindowRateLimiter` backed by Redis 8 with `--requirepass`, `--appendonly yes`, and atomic Lua sorted-set sliding windows so limits are enforced consistently across all API workers and replicas.
- `RATE_LIMIT_FAIL_CLOSED=true` (recommended in `.env.production.example`) returns HTTP `503` if Redis is unreachable rather than bypassing distributed limits. Development defaults to `false` (falls back to in-memory limiting with warning log).

---

## 11. Backups, Restoration & Retention

### Automated / Manual Backup (PostgreSQL Custom Archive)

```bash
# Shell helper (Linux / macOS / Git Bash)
ENV_FILE=.env.production ./scripts/backup-postgres.sh

# Cross-platform Python CLI (works on Windows PowerShell too)
python scripts/ops.py --env-file .env.docker -f docker-compose.yml backup \
  --backup-dir backups/postgres --retention-days 14
```

Backups use `pg_dump -Fc --no-owner --no-privileges`, verify readability via `pg_restore --list`, write a `.sha256` checksum sidecar, and prune `.dump`/`.dump.sha256` files older than `BACKUP_RETENTION_DAYS`.

### Verification & Isolated Restore

```bash
# Restore into an isolated verification database (safe: never touches live DB)
python scripts/ops.py --env-file .env.docker -f docker-compose.yml restore \
  --dump-file backups/postgres/<file>.dump \
  --target-db terratrace_restore_verify

# Shell equivalent
ENV_FILE=.env.production ./scripts/restore-postgres.sh \
  backups/postgres/<file>.dump terratrace_restore_verify
```

Direct restoration over the live `POSTGRES_DB` is refused unless `--force-overwrite-live` is explicitly passed.

### Backing Up Uploaded Documents & Generated Reports

Store encrypted off-host backups of `app_uploads` and `app_reports` alongside PostgreSQL dumps so SHA-256 database records and stored files stay synchronized:

```bash
docker run --rm \
  -v terratrace_app_uploads:/uploads:ro \
  -v terratrace_app_reports:/reports:ro \
  -v "$(pwd)/backups:/backup" \
  alpine tar -czf "/backup/storage_$(date -u +%Y%m%dT%H%M%SZ).tar.gz" -C / uploads reports
```

---

## 12. Operations & Observability

### Health Endpoints

| Endpoint | Purpose | Success | Failure |
| --- | --- | --- | --- |
| `GET /api/v1/health/live` | Backend process liveness | `200` | — |
| `GET /api/v1/health` | Backend + PostgreSQL `SELECT 1` | `200` | `503` |
| `GET /api/v1/health/ready` | DB + writable storage + Redis (if configured) + non-blocking Ollama status | `200` | `503` |
| `GET /api/v1/health/llm` | Ollama connectivity & `qwen3:4b` availability | `200` | `503` |
| `GET /healthz` | Next.js frontend server readiness | `200` | `5xx` |
| `GET /nginx-health` (loopback `127.0.0.1:8080` inside proxy) | Nginx health check | `200` | `5xx` |

### Logs, Correlation IDs & Lifecycle

- Every backend API log is emitted as structured JSON (`timestamp`, `level`, `logger`, `message`, optional `request_id`, `run_id`, `document_id`, `project_id`, `error_code`, `elapsed_ms`).
- `X-Request-ID` is generated by Nginx (`$request_id`) and preserved/returned on responses by FastAPI middleware.
- Passwords, JWTs, refresh tokens, CSRF tokens, password-reset tokens, and raw document contents are never logged.

```bash
# Inspect logs
docker compose --env-file .env.docker logs -f --tail=100 backend
docker compose --env-file .env.docker logs -f --tail=100 proxy frontend postgres redis ollama

# Restart an individual service gracefully
docker compose --env-file .env.docker restart backend

# Updating application containers (zero data loss)
git pull origin main
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml build backend frontend
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml --profile ops run --rm migrate
docker compose --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d backend frontend proxy
```

---

## 13. Troubleshooting

| Symptom | Cause / Resolution |
| --- | --- |
| Backend exits immediately in production | Production validator rejected weak `SECRET_KEY`, `COOKIE_SECURE=false`, wildcard CORS, `EMAIL_DELIVERY_MODE=memory`, non-HTTPS `FRONTEND_BASE_URL`, or unauthenticated `REDIS_URL`. Check `docker compose logs backend`. |
| `413 Payload Too Large` on upload | Check both `MAX_UPLOAD_MB` (backend, default 25 MB) and `NGINX_CLIENT_MAX_BODY_SIZE` (proxy, default `30m`). |
| `502 Bad Gateway` on `/api/` | Backend still starting or unhealthy (`health/ready` failing). Inspect `docker compose ps` and `logs backend postgres redis`. |
| `403 CSRF validation failed` | Ensure browser/client sends `X-CSRF-Token` matching `terratrace_csrf_token` cookie on `POST`/`PUT`/`PATCH`/`DELETE` requests, and `BACKEND_CORS_ORIGINS` matches the external origin. |
| Cookies not stored in browser over HTTP | `COOKIE_SECURE=true` requires HTTPS. Use `docker-compose.yml` (`COOKIE_SECURE=false`) only for local HTTP development; use `docker-compose.prod.yml` with TLS for `COOKIE_SECURE=true`. |
| `/api/v1/health/llm` returns `503` | Ollama is starting or `qwen3:4b` is not pulled into `ollama_models`. Run `./scripts/ollama-pull.sh qwen3:4b`. Non-AI workflows continue working. |
| Tamil PDF text extraction limited | Backend container ships `fonts-lohit-taml` for `pymupdf_story` visual rendering without bundling a ~300+ MB headless Chromium binary. Full HarfBuzz `ToUnicode` Tamil search/copy-paste requires Chromium (`REPORT_PDF_BROWSER_PATH`) in the host or a custom image variant. |
| Port 80 or 443 already bound | Set alternate `HTTP_PORT` / `HTTPS_PORT` (and `HTTPS_REDIRECT_PORT_SUFFIX=:8443` when testing TLS on a non-443 port) in your env file. |

---

## 14. Security Checklist & Known Infrastructure Boundaries

Before exposing TerraTrace AI to the public internet:

- [ ] Replace all secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, SMTP credentials).
- [ ] Install CA-signed TLS certificates (`fullchain.pem`, `privkey.pem`) and schedule automated renewal.
- [ ] Confirm `APP_ENV=production`, `COOKIE_SECURE=true`, `RATE_LIMIT_BACKEND=redis`, `RATE_LIMIT_FAIL_CLOSED=true`.
- [ ] Confirm firewall exposes only ports `80`/`443` (and SSH if needed), never `5432`, `6379`, `8000`, `3000`, or `11434`.
- [ ] Schedule automated off-host encrypted backups for PostgreSQL (`postgres_data`) and storage (`app_uploads`, `app_reports`), and regularly test restoration into an isolated DB.
- [ ] Configure centralized log shipping, uptime alerts on `/api/v1/health/ready`, and disk-usage alerts.
- [ ] Multi-instance background job recovery uses PostgreSQL stale-run grace windows (`UVICORN_WORKERS>1`); for very high-concurrency deployments across multiple hosts, consider extracting LLM and PDF rendering jobs to a dedicated durable queue worker (e.g., Celery/RQ/Arq).
