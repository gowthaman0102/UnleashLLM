# TerraTrace AI — Release Notes (`v1.0.0`)

**Tagline:** Tracing Promises. Verifying Impact.
**Release Date:** 2026-12-31
**Release Tag:** `v1.0.0`
**Database Schema Revision:** `20261230_0012 (head)`

---

## 1. Project Overview

TerraTrace AI is an evidence-assessment and environmental accountability platform developed for the **Unleash LLM Innovation Challenge — Edition 3, Theme T02: Climate & Environment**. It connects environmental clearance commitments, later compliance/monitoring reports, supporting evidence, geospatial site metadata, and authorized human review decisions in a single auditable, bilingual (English / Tamil) platform.

> **Governance Principle:** TerraTrace AI is an evidence-assessment and accountability support tool — **never** an automated legal enforcement engine. AI-generated statements, potential discrepancies, missing periodic filings, and spatial buffer alerts require traceable source verification and authorized human review.

---

## 2. Capability & Readiness Matrix

| Capability | Status | Notes |
| --- | --- | --- |
| Project management, coordinates, team memberships | **Implemented & Tested** | CRUD, search/filter, WGS84 paired coordinates, `ProjectMembership` isolation |
| PDF, DOCX, TXT upload, SHA-256 integrity, supervised extraction | **Implemented & Tested** | Process-isolated timeout containment, `409` referential lock protection, path-traversal guards |
| AI commitment extraction (`qwen3:4b` via Ollama) | **Implemented & Tested** | Prompt-injection boundaries, strict JSON schema, verbatim `DocumentPage` provenance, human review |
| Evidence extraction, tiering & assessments | **Implemented & Tested** | Separates `activity_reported`, `evidence_submitted`, and `outcome_verified`; immutable AI snapshots |
| M:N matching, promise drift & amendment tracking | **Implemented & Tested** | Deterministic Python unit conversion/math; non-violation caveats; authorized vs unverified amendments |
| Portfolio & project analytics | **Implemented & Tested** | Exact 5-state parity with accountability dashboard (Phase 10 fixed `missing_periodic_report` count) |
| Geospatial monitoring & RFC 7946 GeoJSON | **Implemented & Tested** | Dual-mode MapLibre GL WebGL + keyboard-accessible SVG fallback, Haversine buffer alerts, status legend |
| Bilingual English / Tamil reports (`PDF`, `CSV`, `JSON`) | **Implemented & Tested** | 8 report scopes, immutable snapshots, SHA-256 checksums, updated RBAC disclaimers, formula-safe CSV BOM |
| Authentication, JWT cookies, CSRF, refresh rotation, RBAC | **Implemented & Tested** | Argon2id, 4 roles, `37` permissions, lockout, Redis/memory rate limiting, `auth_audit_events` |
| Docker Compose, Nginx reverse proxy, TLS overlay, ops CLI | **Implemented & Tested** | Non-root UID `10001`, isolated internal data network, `migrate` one-shot service, backup/restore |
| Production CA TLS, DNS, SMTP relay, off-host backups, monitoring | **Infrastructure-dependent** | Must be provisioned in target hosting environment prior to public launch |
| Optional NVIDIA GPU acceleration | **Infrastructure-dependent** | `docker-compose.gpu.yml` overlay provided; default CPU `qwen3:4b` tested |
| Full Tamil PDF `ToUnicode` copy-paste inside container | **Partial / Env-dependent** | Local Chrome/Edge (`chromium_skia`) supports full shaping; backend container ships `fonts-lohit-taml` (`pymupdf_story` visual rendering) |
| Automated Playwright browser E2E | **Not run (tool absent)** | Frontend tested with Vitest + React Testing Library; live stack tested via HTTP/API/SSR E2E |
| OCR for scanned image-only PDFs | **Not yet implemented** | Image-only PDFs emit explicit OCR-unavailable warnings |
| Vector / RAG semantic search (`pgvector`) | **Not yet implemented** | Deferred beyond `v1.0.0` |
| Satellite / Sentinel-2 / NDVI remote sensing | **Not yet implemented** | Explicitly reported as `"unavailable"` in API, UI, and reports |

---

## 3. System Architecture & Technology Stack

- **Ingress / Proxy:** Nginx (`nginx:alpine-slim`) — single public entry point, HTTP→HTTPS `301` redirect in production, TLS 1.2/1.3, single `Strict-Transport-Security` header, upload size/timeout tuning, `/docs`/`/redoc`/`/openapi.json` blocked in production, `$remote_addr` client IP forwarding.
- **Frontend:** Next.js `16.5.3` (`output: "standalone"`), React `19.3.1`, TypeScript `5`, Tailwind CSS `4.3.3`, MapLibre GL `6.23.1`, custom SVG charts, same-origin relative API routing behind Nginx, `/healthz` readiness endpoint.
- **Backend:** Python `3.12`, FastAPI `0.128.0`, Pydantic v2, SQLAlchemy `2.0.45`, Alembic `1.17.2`, Psycopg `3.3.2`, Argon2id (`argon2-cffi`), `PyJWT`, PyMuPDF (`fitz`), `python-docx`, `redis==7.4.1`.
- **Data & State:** PostgreSQL `18` (`terratrace_data`, `internal: true`, persistent volume `/var/lib/postgresql`), Redis `8.4.10` (`--requirepass`, AOF persistence, atomic Lua sliding-window rate limiting).
- **AI Inference:** Ollama (`ollama/ollama:0.40.26` container / CPU default, optional `docker-compose.gpu.yml`) with **`qwen3:4b`** default model, persistent `ollama_models` volume, non-blocking readiness checks, deterministic fallbacks, no silent model substitution.

---

## 4. Authentication, Authorization & Security

- **Identity & Sessions:** Argon2id password hashing, password complexity enforcement, JWT access/refresh tokens (`iss`/`aud`/`exp`/`type`/`sid`/`tv`), HTTP-only SameSite cookies, double-submit `X-CSRF-Token` validation, rotating refresh tokens with family reuse revocation, immediate DB-backed session revocation, brute-force lockout, non-enumerating `202` forgot-password flow, single-use SHA-256 reset tokens.
- **RBAC (`4` roles, `37` permissions, `87` mappings):**
  - `administrator`: platform governance, user/role/session/audit management, last-active-admin safeguard.
  - `project_owner`: create/manage owned projects, members, documents, extractions, analyses, geospatial sites, project reports (`403` on self-review/approval and portfolio reports).
  - `reviewer`: inspect and verify/reject commitments, evidence, assessments, matches, findings, amendments, and geospatial sites on assigned projects (`403` on project/document/report deletion or user administration).
  - `stakeholder`: read-only access to assigned projects, approved commitments, approved evidence, completed reports, and authorized downloads.
- **Application & Container Security:** Strict CORS validation (rejects `*` in production), `SECRET_KEY >= 32` non-placeholder requirement, `COOKIE_SECURE=true` in production, `EMAIL_DELIVERY_MODE=memory` disallowed in production, HTTPS `FRONTEND_BASE_URL` required for SMTP in production, `REDIS_URL` auth required in production, request size limits (`413`), path-traversal protection (incl. null-byte/dot-segment checks in both `storage_service.py` and `report_storage_service.py`), formula-safe CSV exports, HTML-escaped PDF rendering, CSP/HSTS/`nosniff`/`DENY` headers, non-root UID `10001` containers, zero published internal DB/Redis/Ollama/API/UI ports, zero secrets logged or committed.

---

## 5. Environmental Accountability Methodology

TerraTrace AI enforces explicit epistemic separation across all UI views, API responses, and generated reports:

1. **Commitment** (original obligation, preserved verbatim with source offsets).
2. **Reported activity** (`activity_reported` — never automatically treated as verified ecological outcome).
3. **Submitted evidence** (`evidence_submitted` — pending review).
4. **Verified evidence** (`outcome_verified` / human-approved).
5. **Measured outcome** (deterministic numeric comparisons and unit conversions in Python, never LLM arithmetic).
6. **Potential discrepancy** (analytical signal awaiting human investigation — e.g., missing report does *not* prove non-execution).
7. **Human-reviewed finding** (confirmed or dismissed with reviewer decision record and audit trail).

---

## 6. English & Tamil Reporting

- Eight report types (`project_accountability`, `environmental_commitments`, `evidence_verification`, `promise_drift_discrepancy`, `environmental_analytics`, `geospatial_project`, `comprehensive_project`, `portfolio_accountability`) in English (`en`) and Tamil (`ta`).
- Preserves original commitment statements and source excerpts verbatim without machine alteration.
- Phase 10 updated both English and Tamil `limitation_body` disclosures to accurately describe Phase 8 RBAC, CSRF, cookie auth, and project-level isolation, and aligned the brand tagline to **`Tracing Promises. Verifying Impact.`**.
- Exports paginated A4 PDFs, UTF-8 BOM formula-sanitized CSVs, and immutable JSON snapshots with SHA-256 checksums.

---

## 7. Phase 10 Key Improvements & Fixes

- **Analytics bug fix:** `analytics_service.py:104` now matches `"missing_periodic_report"` and sums `missing_period_count` (matching `accountability_dashboard_service.py`).
- **Consistency & versioning:** Aligned tagline (`Tracing Promises. Verifying Impact.`), bumped version `0.1.0` → `1.0.0` across config/env templates/Compose/`frontend/package.json`/`package-lock.json`, replaced stale Phase 2 dashboard copy and internal `"Phase X"` badges, removed stale single-user notes from `README.md` and report bundles.
- **WCAG 2.2 AA accessibility & UX:** Global `:focus-visible`, skip link + `#main-content`, `aria-current="page"`, mobile drawer `aria-expanded`/`aria-controls`/Escape/backdrop, contrast fixes (`#596e67` disabled button, `#b45309` amber, `#517166` slate), keyboard-accessible SVG map markers + explicit status legend, missing form `aria-label`s, clickable `/reset-password` link in Admin recovery card, coordinate-pair validation + Cancel links on project forms, and accessible inline confirmations replacing `window.confirm` on project deletion and protecting report/document/site deletions.
- **Security polish:** Added explicit `"\x00"` and `{".", ".."}` rejection in `report_storage_service.py:resolve_download_artifact`.

---

## 8. Verification Summary (`v1.0.0`)

- **Backend:** Ruff lint clean, Ruff format clean (`131` files), `compileall` clean, `alembic current` = `20261230_0012 (head)`, `pytest -v` = **`88 passed, 2 skipped, 1 warning in 53.81s`** (2 skipped = opt-in host live Ollama tests).
- **Frontend:** `npx tsc --noEmit` = `0` errors, ESLint = `0` errors/warnings, Vitest = **`67 passed` (`19` files)**, `NEXT_PUBLIC_API_BASE_URL="" npm run build` = **`24/24` routes** (`output: "standalone"`), `npm audit --omit=dev` = **`0` vulnerabilities**.
- **Container & User Journeys A–D E2E (`tests/verify_phase10_e2e.py`, exit `0`):** All `10/10` stages passed against isolated Docker Compose (`terratrace_p10_*`) covering base/prod/gpu config validation, `v1.0.0` builds, Postgres 18.7 + Redis 8.4.10 + `migrate` + Ollama `0.40.26` (`qwen3:4b` CPU), non-root UIDs, port isolation, tagline & 15 routes, User Journey A (Project Owner), B (Reviewer + SoD + audit), C (Stakeholder approved-only + 403s), D (Admin deactivate/reactivate/session revoke/`30` audit events), EN PDF (`52,896` B) / CSV (`4,400` B) + TA PDF (`64,720` B) / CSV (`5,271` B) + JSON checks, `scripts/ops.py` backup + isolated restore (`1|2|2`), HTTPS overlay (`301`/TLS/single HSTS/`/docs` `404`/`Secure` cookies), weak-secret refusal, and full teardown.

---

## 9. Deployment Requirements & Known Limitations

Before public internet exposure, operators must provide:
1. Strong generated secrets (`SECRET_KEY`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`).
2. CA-signed TLS certificates (`fullchain.pem`, `privkey.pem`), DNS, and firewall rules exposing only `80`/`443`.
3. Production SMTP relay credentials (`EMAIL_DELIVERY_MODE=smtp`, `FRONTEND_BASE_URL=https://...`).
4. Automated off-host encrypted PostgreSQL and storage volume backups with periodic restore drills.
5. Centralized log aggregation, uptime monitoring on `/api/v1/health/ready`, and disk-usage alerts.

**Known limitations:**
- `npm audit` on **dev-only** packages flags 5 advisories in Vitest 3.x (excluded from production Docker image; upgrading Vitest 3→4 is deferred as a major dev-tool change).
- `pip-audit`, `playwright`, and `gh` CLI were not installed in the release build environment.
- Container backend PDF fallback (`pymupdf_story` + `fonts-lohit-taml`) has limited Tamil `ToUnicode` copy-paste compared to `chromium_skia`.
- `build_global_accountability_summary` performs per-project dashboard queries (N+1); suitable for small-to-medium portfolios, optimization target for large multi-hundred-project deployments.
- Multi-host high-concurrency scaling would benefit from an external durable queue worker for AI extraction and PDF rendering.
- Duplicate identical monitoring reports uploaded for the same period/location sum cumulatively unless rejected by a human reviewer.
- Strict verbatim provenance rejects AI candidates that paraphrase source sentences.
- OCR, `pgvector`/RAG semantic search, and Sentinel-2/NDVI satellite monitoring remain unimplemented roadmap items.

---

## 10. Future Enhancements

- Bundled Chromium image variant for full HarfBuzz Tamil `ToUnicode` PDF searchability in containerized deployments.
- Automated Playwright interactive browser E2E suite (desktop + mobile viewports, WebGL MapLibre rendering).
- Durable external job queue (Celery/RQ/Arq) and batched global accountability summary queries for large multi-host deployments.
- OCR pipeline for scanned image-only PDFs, `pgvector` semantic retrieval, and real satellite/NDVI remote-sensing integration.
- Vitest 4.x dev-toolchain upgrade and scheduled dependency vulnerability scanning in CI.
