# TerraTrace AI — Initial Architecture

## System boundaries

TerraTrace AI separates frontend, API, processing services, database, AI providers, and optional external integrations.

```text
Next.js UI
   -> REST API /api/v1
FastAPI application
   -> Project/document/review/report services
   -> SQLAlchemy
PostgreSQL
   -> Relational data and future pgvector semantic retrieval

Document processing
   -> PDF/TXT/DOCX extraction
   -> Extraction runs and page provenance
   -> Supervised worker process and timeout containment
   -> Stale-run recovery and atomic run transitions
   -> Optional OCR service boundary
   -> Page/source tracking

LLM provider abstraction
   -> Ollama/Qwen3 initially
   -> Structured Pydantic validation
   -> Citation verification

MapLibre UI
   -> Project/evidence coordinates from database
   -> Satellite integrations remain unavailable until real data and processing exist
```

## Core data domains

- Users and roles
- Projects
- Documents and document pages
- Document extraction runs
- Commitments and commitment versions
- Reports
- Evidence items
- Drift findings
- Evidence assessments
- Human reviews and comments
- Audit events
- Community submissions

## Source traceability

Every extracted commitment, drift finding, evidence assessment, and report claim must retain source references. Source references include filename, document ID, page number, and supporting quotation where available.

## Deterministic and AI responsibilities

- Deterministic Python logic calculates numbers, dates, units, and normalized comparisons.
- The LLM contextualizes text and produces structured interpretations.
- Pydantic validates structured model output.
- AI output is never treated as a final human decision.
- Critical numerical differences are never delegated to LLM arithmetic.

## Security

- Environment-based configuration
- Placeholder-only `.env.example`
- Secret-free Git history
- Secure upload storage and validation
- Authentication and role-based authorization
- CORS configuration
- Rate limiting for sensitive endpoints
- Audit logging
- No plain-text passwords

## Current state

Phase 1–3 provide the FastAPI/PostgreSQL backend, Next.js frontend, project CRUD, secure uploads, and supervised PDF/TXT/DOCX text extraction (`20261230_0005`). Phase 4 (`20261230_0006`) adds local-only Ollama + Qwen3 AI commitment extraction and human review:

- **LLM Provider Isolation (`backend/app/ai/`):** Replaceable `LLMProvider` abstraction implemented by `OllamaClient` using `httpx` with `trust_env=False`, local loopback URL enforcement, configurable timeouts, exponential retry on transient/format failures, strict JSON-schema enforcement, and no silent model substitution.
- **Prompt Injection Defense & Bounded Chunking:** Untrusted `DocumentPage` text is wrapped inside `<UNTRUSTED_DOCUMENT_DATA>` delimiters and `[SOURCE_BLOCK]` tags. `commitment_chunking.py` preserves document order, PDF/TXT/DOCX provenance conventions, character offsets, and configurable chunk/overlap limits inside `LLM_MAX_INPUT_TOKENS`.
- **Deterministic Validation & Provenance (`commitment_validation.py`):** Pydantic schemas validate AI outputs, deterministic helpers normalize units and parse exact dates without inventing missing day/month fields, and `verify_source_references` rejects any candidate whose page/section/quote does not match a real `DocumentPage` in the target extraction run.
- **Bounded Background Execution & Transactional Persistence (`commitment_job_manager.py`):** `POST /commitments/extract` enqueues jobs on a bounded `ThreadPoolExecutor` (`202 Accepted`) protected by PostgreSQL partial unique index `uq_commitment_extraction_one_processing`, startup stale-run recovery, and atomic commits (failed runs persist zero commitments).
- **Human Review Accountability:** Human edits (`PATCH`) and review decisions (`POST /review`) never overwrite `ai_raw_statement` or the immutable `ai_extraction_snapshot` JSONB, and append `Review` + `AuditEvent` records.

Phase 5 (`20261230_0007` – `20261230_0009`) extends this foundation for evidence accountability:

- **Evidence Tiering & Lock Integrity:** Documents carry `document_role` (`commitment_source`, `evidence_report`, `amendment`, `general`) and reporting period metadata (`0007`), with referential `409 Conflict` lock protection preventing modification or deletion once referenced by verified records or active extraction jobs. `Evidence` (`0008`) separates `activity_reported`, `evidence_submitted`, and `outcome_verified`, backed by `EvidenceExtractionRun` (`uq_evidence_extraction_one_processing`) and granular `EvidenceAssessment` rows.
- **Deterministic Drift & Bounded Matching (`0009`):** `AccountabilityAnalysisRun` (`uq_accountability_analysis_one_processing`) coordinates deterministic dimension scoring + local Qwen3 M:N matching (`CommitmentEvidenceMatch`, approved commitments only) followed by pure deterministic Python drift checks (`detect_promise_drift`, `accountability_units.py`) for unit conversions, quantity shortfalls, deadline delays, periodic reporting cadence gaps, conflicting measurements, and formally authorized vs. unverified `CommitmentAmendment` records. Missing evidence or reports explicitly retain non-violation caveats and require human confirmation (`review_status`, `discrepancy_status`).
- **Accountability & Reassessment Dashboards (`accountability_dashboard_service.py`):** Computes real database-driven metrics, five distinct commitment indicator states, source-linked chronological audit timelines, and stale-analysis detection (`reassessment_needed`) when new evidence or amendments arrive after the latest completed run.

Phase 6 (`20261230_0010`) adds cross-project analytics and spatial intelligence without remote-sensing dependencies:

- **Deterministic Portfolio & Project Analytics (`analytics_service.py`):** Batch-loads commitments, evidence tiers, findings, documents, and geospatial sites across scoped projects in bounded queries, computing Phase 5 indicator parity breakdowns, category linkage coverage, evidence verification funnels, chronological reporting trends, and review queue attention rankings with non-violation disclaimers.
- **Spatial Provenance & GeoJSON Intelligence (`geospatial_service.py`, `GeospatialSite`):** Enforces finite paired WGS84 coordinate bounds at schema and PostgreSQL CHECK constraint levels (`projects`, `evidence`, `geospatial_sites`), verifies same-project foreign key ownership, calculates Haversine great-circle distances and advisory centroid buffer alerts (`outside_advisory_buffer`), logs human spatial verification decisions to `audit_events`, serves RFC 7946 `FeatureCollection` endpoints rendered by the dual-mode MapLibre GL / SVG spatial viewer, and discloses satellite imagery pipelines as explicitly `unavailable`.

Phase 7 (`20261230_0011`) implements persistent bilingual stakeholder reporting and multi-format exports:

- **Immutable Snapshots & Versioning (`Report`, `report_data_builder.py`, `report_job_manager.py`):** Bounded background executor (`REPORT_MAX_CONCURRENT_JOBS`) builds source-traceable snapshots from PostgreSQL across 8 report scopes, preserves version chains via `parent_report_id`, cleans partial/failed artifacts atomically (`report_storage_service.py`), and recovers interrupted runs at startup.
- **Bilingual PDF / CSV / JSON Rendering (`report_translations.py`, `report_summary_service.py`, `report_pdf_renderer.py`, `report_export_service.py`):** Defaults to deterministic English (`en`) / Tamil (`ta`) database summaries with optional local Ollama narrative enrichment, renders CSP-locked HTML-escaped A4 PDFs with HarfBuzz Tamil shaping (`chromium_skia` with portable `pymupdf_story` fallback), exports UTF-8 BOM formula-sanitized CSV datasets and JSON snapshots, and preserves raw commitment/source quotes verbatim.

Phase 8 (`20261230_0012`) adds authentication, session management, RBAC, and project-scoped authorization:

- **Cryptographic Identity & Session Controls (`app/core/security.py`, `app/core/rate_limiter.py`, `app/core/middleware.py`, `app/services/auth_service.py`):** Uses Argon2id password hashing, signed JWT access/refresh tokens validated on `iss`/`aud`/`exp`/`type`/`tv` claims, HTTP-only SameSite cookies with double-submit `X-CSRF-Token` verification (`Bearer` header supported for programmatic clients), rotating refresh sessions with `token_family_id` replay revocation, account lockout after failed attempts, per-IP and per-account sliding-window rate limiting (`429`), request body limits (`413`), HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, HSTS in production), and immutable `auth_audit_events`.
- **RBAC & Project Isolation (`app/core/rbac.py`, `app/api/deps.py`, `app/services/admin_service.py`):** Enforces backend permission checks (`users:read/manage`, `roles:read/manage`, `sessions:manage`, `audit:read`, resource permissions across projects/documents/commitments/evidence/accountability/analytics/geospatial/reports) and per-project `ProjectMembership` isolation preventing cross-project IDOR, owner self-approval, privilege escalation, and unauthorized document/report artifact downloads.
- **Role Matrix (`4` System Roles, `37` Permissions):**
  - `administrator`: Full platform administration, cross-project visibility, portfolio reporting, last-admin demotion/deactivation guard.
  - `project_owner`: Create owned projects, manage project members (without elevating privileges), manage documents/extractions/analysis/sites/project reports (`403` on verification/review approvals and portfolio reports).
  - `reviewer`: Verify/reject commitments, evidence, assessments, matches, findings, amendments, and geospatial sites on assigned projects (`403` on project/document/report deletion or user administration).
  - `stakeholder`: Read-only access to assigned projects, permitted (approved) commitments, approved evidence, completed reports, and authorized downloads.

Phase 9 packages the application for reproducible container deployment without altering Phase 1–8 domain logic (see [DEPLOYMENT.md](DEPLOYMENT.md)):

- **Ingress & Network Segmentation (`docker-compose.yml`, `docker-compose.prod.yml`, `docker/nginx/`):** Nginx (`nginx:alpine-slim`) serves as the single public entry point, routing `/api/*` to FastAPI (`backend:8000`) and `/*` to Next.js standalone (`frontend:3000`). Production overlay enforces HTTP→HTTPS `301` redirect, TLS 1.2/1.3, single HSTS header, blocked `/docs`/`/redoc`/`/openapi.json`, `cap_drop: [ALL]`, and `no-new-privileges:true`. PostgreSQL 18 and Redis 8 reside exclusively on internal Docker network `terratrace_data` (`internal: true`); Ollama (`ollama/ollama:0.40.26`, CPU default with optional `docker-compose.gpu.yml`) resides on `terratrace_app` without published host ports.
- **Same-Origin Reverse Proxy Compatibility (`frontend/next.config.ts`, `frontend/src/lib/api.ts`):** Next.js compiles with `output: "standalone"` and exposes `/healthz`; when built with `NEXT_PUBLIC_API_BASE_URL=""`, browser requests and file download links use relative `/api/v1/...` paths so cookies, CSRF tokens, and refresh rotation stay first-party without leaking internal container hostnames.
- **Distributed Rate Limiting, SMTP & Multi-Worker Safety (`app/core/rate_limiter.py`, `app/services/email_service.py`, `app/core/config.py`, `app/api/v1/health.py`):**
  - `AdaptiveRateLimiter` selects atomic Redis Lua sliding-window limiting (`RedisSlidingWindowRateLimiter`) when `REDIS_URL` or `REDIS_PASSWORD` is configured, while retaining the in-process `SlidingWindowRateLimiter` for single-worker local development and optional fail-closed (`RATE_LIMIT_FAIL_CLOSED=true`) protection in production.
  - `email_service.py` supports `disabled`, `smtp` (TLS/SSL, no token logging, HTTPS reset-link enforcement in production), and test-only `memory` mode (rejected in production).
  - `Settings` synthesizes `DATABASE_URL` and `REDIS_URL` from `POSTGRES_*` / `REDIS_*` component env vars using `quote_plus` so operator CLI commands (`docker compose exec backend python -m app.cli create-admin`) function identically without shell entrypoint wrappers.
  - Multi-worker (`UVICORN_WORKERS>1`) startup and active-run recovery in job managers use stale-grace cutoffs rather than treating sibling workers' active `INSTANCE_ID` jobs as orphaned.
  - `GET /api/v1/health/ready` aggregates PostgreSQL, writable storage volumes, optional Redis, and non-blocking Ollama availability checks.
- **Persistent Volumes & Controlled Migrations:** Named volumes isolate `postgres_data` (`/var/lib/postgresql`), `redis_data` (`/data`), `ollama_models` (`/root/.ollama`), `app_uploads`, `app_reports`, and `app_extraction_temp` (non-root UID `10001`). Alembic runs exclusively via the explicit one-shot `migrate` service (`profiles: ["ops"]`). Backups use verified `pg_dump -Fc` archives with `.sha256` checksums and isolated restore checks (`scripts/backup-postgres.sh`, `scripts/restore-postgres.sh`, `scripts/ops.py`).

Phase 10 (`v1.0.0`) finalizes refinement, consistency, accessibility, and release readiness without altering the core architecture:

- **Consistency & Domain Parity:** Fixed `analytics_service.py` to match `"missing_periodic_report"` (summing `missing_period_count` for exact parity with `accountability_dashboard_service.py`), updated English/Tamil report `limitation_body` disclaimers to accurately document Phase 8 RBAC/CSRF/project isolation, aligned tagline to **`Tracing Promises. Verifying Impact.`**, bumped `APP_VERSION` / `frontend/package.json` to `1.0.0`, and aligned null-byte/dot-segment traversal guards in `report_storage_service.py` with `storage_service.py`.
- **UI/UX & WCAG 2.2 AA Accessibility:** Added global `:focus-visible` styling, skip-to-main-content link, `aria-current="page"`, mobile drawer `aria-expanded`/`aria-controls`/Escape/backdrop, accessible contrast updates (`#596e67` disabled button, `#b45309` amber & `#517166` slate chart/map markers), keyboard-accessible SVG map markers + explicit status legend, form `aria-label`s, client-side coordinate-pair validation, and inline `role="alertdialog"`/inline confirmation controls for destructive project/report/document/site deletions.
- **Known Architectural Scaling Note:** `build_global_accountability_summary` iterates per project calling `build_project_accountability_dashboard` (N+1 queries across many projects); acceptable for small-to-medium portfolios and noted as a future optimization target alongside durable external job queues for multi-host scaling.
