# TerraTrace AI

**Tracing Promises. Verifying Impact.**

TerraTrace AI is an evidence-assessment and environmental accountability platform for connecting environmental commitments, later reports, supporting evidence, and human review.

The project is being developed for the Unleash LLM Innovation Challenge — Edition 3, Theme T02: Climate & Environment.

> TerraTrace AI is an evidence-assessment tool, not an automated legal enforcement system. AI findings require source traceability and human review.

## Current status

**Release `v1.0.0` (Phases 0–10 complete)** — TerraTrace AI is fully implemented and verified across `projects`, `documents`, AI `commitments`, `evidence`, `accountability`, `analytics`, `geospatial`, bilingual English/Tamil `reports`, RBAC `auth`/`admin`, Docker Compose deployment, Nginx reverse proxy with HTTPS overlay, Redis distributed rate limiting, SMTP password-reset delivery, operational health/readiness endpoints, PostgreSQL backup/restore tooling, and WCAG 2.2 AA accessibility refinements.

See [documentation/RELEASE_NOTES.md](documentation/RELEASE_NOTES.md) for the complete v1.0.0 capability matrix, verification summary, and limitations, and [documentation/DEPLOYMENT.md](documentation/DEPLOYMENT.md) for container deployment, TLS, Ollama model, SMTP, backup/restore, and troubleshooting instructions.

## Implemented architecture

- Frontend: Next.js `16.5.3` (App Router, `output: "standalone"`), TypeScript, Tailwind CSS `4.3.3`, custom SVG analytics charts, MapLibre GL (`maplibre-gl` with SVG coordinate fallback)
- Backend: Python `3.12`, FastAPI `0.128.0`, Pydantic, SQLAlchemy `2.0`, Alembic `1.17`, Psycopg `3`
- Database: PostgreSQL `18` (`20261230_0012 (head)`)
- Distributed state / rate limiting: Redis `8.4.10` (`--requirepass`, AOF, atomic Lua sliding-window limiter)
- Document processing: PyMuPDF (`fitz`), `python-docx` extraction with supervised timeout containment; OCR service boundary remains unimplemented
- AI: Qwen3 (`qwen3:4b` default) through local/private Ollama with a replaceable provider abstraction and deterministic fallbacks
- Authentication & Security: Argon2id hashing, JWT HTTP-only SameSite cookies + double-submit CSRF, rotating refresh tokens with reuse revocation, 4-role RBAC (`37` permissions), project-level isolation, security headers
- Deployment: Docker Compose (base, `prod` HTTPS/TLS overlay, optional `gpu` overlay), Nginx (`nginx:alpine-slim`) single public entry point, non-root UID `10001` application containers

## Repository structure

```text
.
├── backend/             FastAPI application and backend tests
├── frontend/            Next.js application
├── documentation/       Architecture, plan, status, testing, and development log
├── docker/              Container configuration
├── scripts/             Development and validation scripts
├── tests/               Cross-service integration tests
├── data/synthetic/      Clearly labelled synthetic demonstration data
├── .env.example         Placeholder-only environment configuration
└── README.md            Project overview and setup entry point
```

## Development workflow

Development proceeds in controlled phases. Every meaningful task updates `documentation/DEVELOPMENT_LOG.md`, and every completed phase updates project status, is verified, committed, and pushed to the configured GitHub remote.

## Phase 0 acceptance

- Existing repository and remote verified
- Runtime versions inspected
- Project structure established
- Engineering implementation plan created
- Mandatory documentation created
- Git workflow documented
- Initial repository checks completed
- Phase 0 committed and pushed

## Setup

### Backend foundation

```powershell
cd backend
python -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Copy the root `.env.example` to `.env` and replace placeholder values locally. Never commit `.env` or real credentials.

The health endpoints are:

- `GET /api/v1/health/live` — application liveness
- `GET /api/v1/health` — application and real PostgreSQL connection test

OpenAPI documentation is available at `/docs`, `/redoc`, and `/openapi.json`.

Database migrations are managed with Alembic:

```powershell
cd backend
.\\.venv\\Scripts\\alembic.exe upgrade head
```

Do not run migrations against an unknown database. Verify the target database and credentials before applying schema changes.

### Frontend foundation

```powershell
cd frontend
npm install
npm run dev
```

Create `frontend/.env.local` from `frontend/.env.example` when a backend URL other than `http://localhost:8000` is required.

Frontend verification:

```powershell
npm test
npm run lint
npm run build
```

The landing page is `/`, and the dashboard shell is `/dashboard`.

### Phase 3 Stage 1 project management

Supports project create/list/detail/update/delete through FastAPI and PostgreSQL with search and status filtering. *(Historical note: Phase 3 initially ran without auth; Phase 8 added full JWT, CSRF, RBAC, and project-level isolation across all project endpoints.)*

### Phase 3 Stage 2 document uploads

The upload API accepts PDF, TXT, and DOCX files up to the configured maximum. The backend validates extension, MIME type, content signature/container structure, UTF-8 TXT text, and size. Uploaded files are stored outside the public frontend directory with UUID-based filenames, SHA-256 hashes, and metadata persistence in PostgreSQL.

Upload configuration in root `.env`:

```text
UPLOAD_DIR=storage/uploads
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_EXTENSIONS=.pdf,.txt,.docx
```

`UPLOAD_DIR` may be absolute or relative to the repository root. Relative paths are resolved from the repository root. Keep upload storage outside `frontend/public`.

Frontend upload configuration:

```text
NEXT_PUBLIC_MAX_UPLOAD_MB=25
```

The project detail page displays documents for that project and provides file selection/upload with supported-format, maximum-size, uploading, success, error, and refreshed-list states. Upload stores the file and metadata only; text extraction and processing are not started.

### Phase 3 Stage 3 text extraction

The project document interface now supports synchronous PDF/TXT/DOCX extraction, extraction status, retry, explicit re-extraction, page/section preview, and extraction-run history. PDF extraction uses PyMuPDF page-by-page text. TXT uses UTF-8/UTF-8-sig and form-feed page splitting. DOCX uses python-docx paragraphs/tables in document order with a logical page 1 and paragraph/table source references.

Extraction settings:

```text
MAX_EXTRACTION_PAGES=1000
MAX_TEXT_PER_PAGE_CHARS=500000
MAX_TOTAL_TEXT_CHARS=5000000
EXTRACTION_TIMEOUT_SECONDS=120
```

Image-only PDF pages receive an OCR-unavailable warning. OCR is not performed. Encrypted, malformed, unsupported, or corrupted documents fail safely. Extraction runs retain history and successful runs remain available after explicit re-extraction.

### Stage 3 correction limits

Extraction uses a supervised child process with genuine timeout termination. Windows uses a verified Job Object lifecycle and process-start-time registry. Linux process groups are supported; macOS process containment is not currently verified. Hard power loss cannot guarantee cleanup. Startup cleanup protects registry entries whose worker or supervisor is still alive.

DOCX paragraph/table blocks retain paragraph/table source references. DOCX ZIP/XML preflight limits entries, decompressed sizes, compression ratios, DTD/entity declarations, duplicate entries and embedded executable/active content. These preflight checks do not control python-docx's internal XML parser.

### Phase 4 AI commitment extraction and human review

TerraTrace AI extracts structured environmental commitments from successfully extracted `DocumentPage` records using local Ollama + Qwen3 (`qwen3:4b` default), deterministic validation, source provenance verification, PostgreSQL persistence, and human review workflows.

#### Ollama and Qwen3 setup

1. Install Ollama (<https://ollama.com>) and verify `ollama --version`.
2. Pull the configured Qwen3 model:

```powershell
ollama pull qwen3:4b
```

3. Start the local Ollama API server on port `11434` (if the desktop service is not already listening):

```powershell
ollama serve
```

#### Phase 4 environment variables

```text
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen3:4b
OLLAMA_TIMEOUT_SECONDS=120
OLLAMA_MAX_RETRIES=2
LLM_MAX_INPUT_TOKENS=4096
LLM_MAX_OUTPUT_TOKENS=2048
LLM_CHUNK_SIZE_CHARS=4500
LLM_CHUNK_OVERLAP_CHARS=400
LLM_MAX_CONCURRENT_JOBS=2
LLM_ENABLE_THINKING=false
```

`OLLAMA_BASE_URL` is restricted to local loopback hosts (`localhost`, `127.0.0.1`, `::1`). The frontend never communicates directly with Ollama.

#### Phase 4 API endpoints

- `GET /api/v1/health/llm` — Ollama connectivity and configured model check
- `POST /api/v1/documents/{document_id}/commitments/extract` — initiate bounded background AI extraction (`202 Accepted`, `?reextract=true` for explicit re-extraction)
- `GET /api/v1/documents/{document_id}/commitment-extraction-runs` — AI extraction run history
- `GET /api/v1/documents/{document_id}/commitment-extraction-runs/{run_id}` — run status and chunk progress
- `GET /api/v1/documents/{document_id}/commitments` — commitments for a document
- `GET /api/v1/projects/{project_id}/commitments` — searchable/filterable project commitment listing
- `GET /api/v1/projects/{project_id}/commitments/summary` — backend-derived project metrics and failed job counts
- `GET /api/v1/commitments/{commitment_id}` — commitment detail with immutable AI baseline, review history, and source page excerpts
- `PATCH /api/v1/commitments/{commitment_id}` — human field editing preserving `ai_extraction_snapshot`
- `POST /api/v1/commitments/{commitment_id}/review` — human review decision (`approved`, `rejected`, `needs_correction`)

#### Known limitations (Phase 4 historical baseline)

- Scanned image-only PDF pages remain unextractable without OCR.
- Automated external legal enforcement, vector/RAG search, and satellite spatial pipelines remain outside scope. *(Authentication/RBAC and container deployment were subsequently delivered in Phases 8 and 9.)*

### Phase 5 Evidence and Accountability

Phase 5 adds end-to-end evidence management, extraction, M:N commitment-to-evidence matching, deterministic promise drift detection, amendment tracking, human verification, reassessment workflows, and project/global accountability dashboards (`20261230_0007` through `20261230_0009`):

- **Evidence documents (`Stage 5.1`):** Upload metadata (`document_role`, `document_date`, `reporting_period_start`, `reporting_period_end`, `description`), `PATCH /api/v1/documents/{document_id}/metadata`, `DELETE /api/v1/documents/{document_id}`, and `409 Conflict` lock protection when referenced by verified records or active extraction jobs.
- **Evidence extraction & classification (`Stage 5.2`):** Bounded Qwen3 extraction over verified `DocumentPage` rows distinguishing `evidence_tier` (`activity_reported`, `evidence_submitted`, `outcome_verified`), deterministic unit/date/period normalization, `EvidenceAssessment` activity-vs-outcome evaluations, immutable `ai_extraction_snapshot` preservation, and `evidence` review endpoints (`POST /documents/{id}/evidence/extract`, `GET /projects/{id}/evidence`, `GET/PATCH /evidence/{id}`, `POST /evidence/{id}/assessments`, `POST /evidence/{id}/review`, `POST /assessments/{id}/review`).
- **Matching & promise drift (`Stages 5.3–5.5`):** Bounded `AccountabilityAnalysisRun` execution (`POST /projects/{id}/accountability/analyze`), M:N matching only against `approved` commitments (`GET /projects/{id}/matches`, `GET/POST /commitments/{id}/matches`, `POST /matches/{id}/review`, `GET /projects/{id}/unmatched-commitments`), deterministic unit conversion (`accountability_units.py`), missed-deadline / delayed-implementation / missing-periodic-report / quantity-shortfall / contradictory-evidence / amendment findings (`GET /projects/{id}/findings`, `POST /findings/{id}/review`), and `CommitmentAmendment` authorization workflows (`GET /projects/{id}/amendments`, `POST /commitments/{id}/amendments`, `POST /amendments/{id}/review`) with reassessment support (`?reassess=true`).
- **Accountability dashboards (`Stage 5.6`):** `GET /api/v1/projects/{project_id}/accountability` and `GET /api/v1/accountability/summary`, five distinct commitment indicator states (`no_evidence_submitted`, `evidence_submitted_unreviewed`, `evidence_verified`, `potential_discrepancy_identified`, `discrepancy_confirmed`), audit timeline linking back to source documents, and Next.js `/evidence`, `/accountability`, and `/projects/[id]/accountability` routes.

### Phase 6: Advanced Analytics and Geospatial Intelligence

Phase 6 adds deterministic cross-project portfolio analytics, WGS84 spatial site verification, and GeoJSON/MapLibre spatial intelligence (`20261230_0010`):

- **Analytics (`backend/app/services/analytics_service.py`):** `GET /api/v1/analytics/overview` and `GET /api/v1/analytics/projects/{project_id}` using batch SQL loading with filters for `project_id`, `state`, `status`, `category`, `date_from`/`date_to`, and `granularity=month|quarter`. Computes Phase 5 5-state parity breakdowns, category evidence linkage ratios, evidence verification funnels across tiers, discrepancy classifications, reporting timelines, and project review queue attention rankings.
- **Geospatial Intelligence (`backend/app/services/geospatial_service.py`):** `geospatial_sites` table (`0010`) with source provenance (`source_document_id`, `commitment_id`, `evidence_id`) and human verification (`POST /api/v1/geospatial/sites/{site_id}/review`), `GET/POST /api/v1/projects/{project_id}/sites`, `PATCH/DELETE /api/v1/geospatial/sites/{site_id}`, `PATCH /api/v1/evidence/{evidence_id}/coordinates`, and RFC 7946 GeoJSON `GET /api/v1/geospatial/map` supporting bounding box (`bbox`) and Haversine proximity search (`near_lat`, `near_lon`, `radius_km`), advisory buffer alerts, regional rollups, unmapped project lists, and explicit satellite unavailability status.
- **Frontend Views:** Next.js `/analytics` (interactive SVG charts & filterable portfolio comparisons), `/geospatial` (dual-mode MapLibre GL WebGL vector/GeoJSON viewer with interactive SVG fallback, proximity filters, spatial advisories, and explicit satellite-unavailability banner), upgraded `/dashboard` portfolio summary widget, and `ProjectGeospatialPanel` on `/projects/[id]`.

### Phase 7: Reports and Stakeholder Communication

Phase 7 adds persistent, versioned, bilingual (English `en` and Tamil `ta`) stakeholder accountability reporting and exports (`20261230_0011`):

- **Report Types & Immutable Snapshots (`reports` table, `report_data_builder.py`):** Supports `project_accountability`, `environmental_commitments`, `evidence_verification`, `promise_drift_discrepancy`, `environmental_analytics`, `geospatial_project`, `comprehensive_project`, and `portfolio_accountability`. Captures immutable database-grounded JSON snapshots, SHA-256 checksums, page counts, provenance stages (separating AI extraction/assessments and unconfirmed discrepancies from human-confirmed records), and overdue deadlines.
- **Bilingual PDF, CSV, and JSON Exports (`report_pdf_renderer.py`, `report_export_service.py`):** Generates paginated TerraTrace AI PDFs with running headers/footers, repeated `<thead>` table headers, and HarfBuzz Tamil Unicode shaping (`chromium_skia` using local Chromium/Edge with fallback to `pymupdf_story`), UTF-8 BOM CSV exports with formula-injection neutralization, and machine-readable JSON exports stored atomically under `REPORT_DIR` (`storage/reports`).
- **Executive Summary & Lifecycle (`report_summary_service.py`, `report_job_manager.py`, `api/v1/reports.py`):** Deterministic English/Tamil executive summaries by default with optional local `qwen3:4b` narrative enrichment (`include_ai_summary=true`) that falls back safely when Ollama is unavailable. Endpoints: `POST /api/v1/reports`, `GET /api/v1/reports`, `GET /api/v1/reports/{id}`, `GET /api/v1/reports/{id}/status`, `POST /api/v1/reports/{id}/regenerate`, `DELETE /api/v1/reports/{id}`, `GET /api/v1/reports/{id}/download/{pdf|csv|json}`, and `/export/csv`, `/export/json`.
- **Frontend Reports Console:** Next.js `/reports` workspace integrated into sidebar navigation, `/dashboard` quick links, and `/projects/[id]` (`Stakeholder reports`), supporting type/scope/period/language generation, live polling, history filtering, version regeneration, SHA-256 inspection, and artifact downloads.

#### Known limitations (Phase 7 historical baseline)

- *(Superseded note: Authentication/RBAC and multi-user project authorization were delivered in Phase 8.)*
- Satellite imagery and remote-sensing verification (Sentinel-2 / NDVI / land-cover change detection) remain unavailable and are explicitly reported as `"unavailable"` in API responses, UI maps, and generated reports.
- OCR for scanned image-only PDFs and vector/RAG retrieval remain unimplemented.
- High-fidelity HarfBuzz Tamil PDF text extractability (`ToUnicode` search/copy-paste) uses local headless Chrome/Edge when available; environments without Chrome/Edge use the PyMuPDF `Story` fallback (`pymupdf_story`), which renders Tamil glyph shapes visually cleanly via `Nirmala.ttc`/`NotoSansTamil` but produces limited `ToUnicode` ligature copy-paste mappings.
- Identical duplicate monitoring reports uploaded for the same period and location will sum cumulatively in deterministic shortfall checks unless a human reviewer rejects the duplicate evidence item.
- Strict verbatim source-quote provenance verification rejects AI candidates when the local model paraphrases or reorders source sentences instead of quoting verbatim.
- Real LLM extraction, matching, and optional AI report narratives require `ollama serve` running locally on port `11434` with `qwen3:4b` installed.

### Phase 8: Authentication and Security

Phase 8 secures the platform with Argon2id password hashing, JWT + HTTP-only SameSite cookies, CSRF protection, refresh-token rotation with reuse detection, RBAC, project-level authorization, security headers, rate limiting, and audit trails (`20261230_0012`):

- **Roles & Permissions (`app/core/rbac.py`, `app/models/auth.py`):** Seeds `administrator`, `project_owner`, `reviewer`, and `stakeholder` alongside `37` granular permission codes and `87` role-permission mappings across `roles`, `permissions`, `role_permissions`, `user_roles`, `project_memberships`, `user_sessions`, `password_reset_tokens`, and `auth_audit_events`.
- **Authentication & Recovery (`app/api/v1/auth.py`, `app/services/auth_service.py`):**
  - `POST /api/v1/auth/register` — self-registration strictly defaulting to lowest-privilege `stakeholder` with Argon2id hashing (`extra="forbid"` blocks mass-assignment escalation).
  - `POST /api/v1/auth/login` — brute-force lockout protection, per-IP and per-account sliding-window rate limiting (`429 Retry-After`), HTTP-only `terratrace_access_token` / `terratrace_refresh_token` cookies, and `terratrace_csrf_token` double-submit token.
  - `POST /api/v1/auth/refresh` — rotating refresh-token chain revoking entire token family + incrementing `token_version` on replay detection.
  - `POST /api/v1/auth/logout`, `GET/PATCH /api/v1/auth/me`, `POST /api/v1/auth/change-password`, `POST /api/v1/auth/forgot-password` (non-enumerating `202`), `POST /api/v1/auth/reset-password` (single-use SHA-256 token), `GET /api/v1/auth/sessions`, `POST /api/v1/auth/sessions/{id}/revoke`.
- **Administration & Project Isolation (`app/api/v1/admin.py`, `app/api/v1/projects.py`, `app/api/deps.py`):**
  - Global admin routes under `/api/v1/admin/*` (`users`, `roles`, `permissions`, `sessions`, `audit-events`, last-active-administrator safety checks).
  - Explicit `ProjectMembership` authorization across projects, document downloads (`GET /api/v1/documents/{id}/download`), commitments, evidence, matches, findings, amendments, geospatial sites, analytics, and report downloads (`project_owner` cannot self-review; `stakeholder` sees completed reports, approved evidence, and approved commitments only).
- **Operator Initialization (No Hardcoded Credentials):** Create the initial administrator safely via CLI:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.cli create-admin --email admin@example.org --full-name "Platform Administrator"
```

- **Production Security Configuration:** Setting `APP_ENV=production` enforces non-default `SECRET_KEY` (>= 32 chars), `COOKIE_SECURE=true`, explicit non-wildcard `BACKEND_CORS_ORIGINS`, disabled `/docs`/`/redoc`/`/openapi.json`, and HSTS (`Strict-Transport-Security`). Review `.env.example` for all auth, JWT, cookie, rate-limit, and body-limit variables.
- **Frontend Auth & Admin Routes:** `/login`, `/register`, `/forgot-password`, `/reset-password`, `/profile`, `/admin`, `/unauthorized`, session-expiration handling in `AuthProvider` / `DashboardShell`, `ProjectMembersPanel` on `/projects/[id]`, and HTTP security headers in `frontend/next.config.ts`.

#### Known limitations (Phase 8)

- Public email/SMTP delivery for password reset tokens is not connected yet; `POST /api/v1/auth/forgot-password` delegates tokens to an internal delivery hook (without logging or exposing tokens publicly), and administrators can issue out-of-band single-use recovery tokens via `POST /api/v1/admin/users/{id}/password-reset-token`.
- Rate limiting uses a bounded in-memory sliding-window store per backend worker process; multi-instance horizontal scaling in Phase 9 will need shared Redis/external rate-limit backing.
- Legacy pre-Phase-8 projects (`created_by_id IS NULL`) require administrator access or explicit `ProjectMembership` assignment for non-admin users.
- Local development uses `COOKIE_SECURE=false` over plain HTTP `localhost`; TLS/HTTPS termination and `COOKIE_SECURE=true` are mandatory before any networked deployment.

### Phase 9: Integration and Deployment

Phase 9 packages TerraTrace AI for reproducible, security-hardened container deployment via Docker Compose without modifying Phase 1–8 business logic:

- **Containerized Stack (`docker-compose.yml`, `docker-compose.prod.yml`, `docker-compose.gpu.yml`):**
  - `postgres` (`postgres:18-alpine`) and `redis` (`redis:8.4.10-alpine` with `--requirepass` and AOF) on isolated internal network `terratrace_data` (`internal: true`, zero published host ports).
  - `ollama` (`ollama/ollama:0.40.26`, default CPU with optional NVIDIA overlay `docker-compose.gpu.yml`, persistent `ollama_models` volume, `qwen3:4b` default model, zero published host ports).
  - One-shot `migrate` service (`profiles: ["ops"]`) running `alembic upgrade head` explicitly outside API workers.
  - `backend` (`docker/backend.Dockerfile`, `requirements.prod.txt`, non-root UID `10001`, persistent `app_uploads`/`app_reports`/`app_extraction_temp` volumes, `fonts-lohit-taml` for Tamil PDF fallback, configurable `UVICORN_WORKERS`, graceful shutdown).
  - `frontend` (`docker/frontend.Dockerfile`, Next.js `16.5.3` `output: "standalone"`, non-root UID `10001`, `/healthz` readiness route, same-origin reverse-proxy API base URL `""`).
  - `proxy` (`nginx:alpine-slim`, single public entry point, HTTP→HTTPS `301` redirect in prod, TLS 1.2/1.3, single HSTS header, upload size/timeout limits, blocks `/docs`/`/redoc`/`/openapi.json` in prod, `X-Request-ID` forwarding, `$remote_addr` rate-limit client IP protection).
- **Distributed Rate Limiting, SMTP & Readiness (`app/core/rate_limiter.py`, `app/services/email_service.py`, `app/api/v1/health.py`, `app/core/config.py`):**
  - Atomic Redis Lua sliding-window rate limiter (`RATE_LIMIT_BACKEND=auto|memory|redis`, `RATE_LIMIT_FAIL_CLOSED`) preserving existing in-process fallback.
  - Configurable TLS/SSL SMTP password-reset delivery (`EMAIL_DELIVERY_MODE=disabled|smtp|memory`) without logging tokens, preserving non-enumerating `202` responses and rejecting `memory` mode or plain HTTP links in production.
  - `Settings` synthesizes `DATABASE_URL` and `REDIS_URL` from `POSTGRES_*` / `REDIS_*` component env vars (URL-encoded) so `docker compose exec backend python -m app.cli ...` works directly without entrypoint wrappers.
  - `GET /api/v1/health/ready` (plus `/health` and `/health/ready` aliases) reports DB, writable storage, Redis status, and non-blocking Ollama status; multi-worker orphaned-job recovery respects stale-grace thresholds so sibling workers' active jobs are preserved.
- **Operational Tooling (`scripts/backup-postgres.sh`, `scripts/restore-postgres.sh`, `scripts/ollama-pull.sh`, `scripts/generate-self-signed-cert.sh`, `scripts/ops.py`):** Verified `pg_dump -Fc` backups with `.sha256` sidecars, retention pruning, isolated database restoration checks, and live protection against accidental live-DB overwrites.
- **Quick Start (Docker):**

```bash
cp .env.docker.example .env.docker
# Replace all CHANGE_ME_* values in .env.docker first.
docker compose --env-file .env.docker build
docker compose --env-file .env.docker up -d postgres redis
docker compose --env-file .env.docker --profile ops run --rm migrate
docker compose --env-file .env.docker up -d ollama backend frontend proxy
./scripts/ollama-pull.sh qwen3:4b
docker compose --env-file .env.docker exec backend \
  python -m app.cli create-admin --email admin@example.org --full-name "Platform Administrator"
```

Full production HTTPS, GPU, SMTP, backup/restore, update, and troubleshooting documentation lives in [documentation/DEPLOYMENT.md](documentation/DEPLOYMENT.md).

#### Known limitations (Phase 9)

- Real CA-signed TLS certificates, domain DNS, production SMTP relay credentials, cloud firewall rules, and off-host encrypted backup storage must be provisioned in the target hosting environment before public launch.
- Backend container uses `fonts-lohit-taml` + `pymupdf_story` for portable Tamil/English PDF rendering without bundling headless Chromium; full HarfBuzz `ToUnicode` Tamil search/copy-paste requires Chromium (`REPORT_PDF_BROWSER_PATH`).
- Host-local single-container deployment supports multi-worker Uvicorn with Redis rate limiting and PostgreSQL stale-run grace windows; multi-host horizontal scaling would benefit from an external durable job queue for AI extraction and PDF rendering.
- OCR for image-only PDFs, vector/RAG semantic search, and satellite/NDVI remote-sensing (`"unavailable"`) remain outside Phase 9 scope.

### Phase 10: Final Refinement and Release (`v1.0.0`)

Phase 10 completes UI/UX refinement, WCAG 2.2 AA accessibility hardening, release-candidate bug fixes, full automated testing, User Journeys A–D live Docker E2E verification, and release documentation:

- **Bug Fixes & Consistency:** Fixed `missing_periodic_report` analytics parity in `analytics_service.py` (previously misspelled `"missed_periodic_report"`), updated stale single-user/Phase 8 disclaimers in English and Tamil report bundles (`report_translations.py`), aligned tagline to **`Tracing Promises. Verifying Impact.`** across landing/metadata/PDFs, bumped release version to `1.0.0`, and added explicit null-byte/dot-segment guards in `report_storage_service.py`.
- **UI/UX & WCAG 2.2 AA Accessibility:** Added global `:focus-visible` outlines, skip-to-main-content link, `aria-current="page"`, mobile drawer `aria-expanded`/`aria-controls`/Escape/backdrop, darkened low-contrast disabled button & amber/gray chart/map colors (`#596e67`, `#b45309`, `#517166`), keyboard-focusable SVG map markers + explicit marker status legend, missing form `aria-label`s, coordinate pair validation + Cancel links, and accessible inline confirmation dialogs replacing `window.confirm` on project deletion and protecting report/document/site deletions.
- **Verification & Release Docs:** See [documentation/RELEASE_NOTES.md](documentation/RELEASE_NOTES.md) and [documentation/TESTING_REPORT.md](documentation/TESTING_REPORT.md) for complete `v1.0.0` verification results (`88 passed, 2 skipped` backend pytest; `67 passed` frontend Vitest; `10/10` Docker + User Journeys A–D E2E with real `qwen3:4b`).

## Safety and data labeling

Synthetic demonstration records must be explicitly labeled as synthetic. The application must never present synthetic records as actual government records or real environmental findings.
