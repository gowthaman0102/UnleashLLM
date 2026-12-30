# TerraTrace AI — Detailed Implementation Plan

## Phase 0 — Repository Inspection and Engineering Plan

### Objective
Verify the existing repository and environment, establish a controlled Git workflow, create the project structure, and document the complete development sequence.

### Repository inspection
- Verify the current workspace and Git repository.
- Verify the configured remote.
- Verify branch and working-tree status.
- Inspect runtime versions and installed tools.
- Preserve existing user work.
- Determine whether the remote repository is empty or contains existing history.

### Engineering plan
1. Establish repository structure and documentation.
2. Build backend foundation, database models, migrations, health endpoint, and tests.
3. Build frontend foundation and design system.
4. Add project and document management.
5. Add Ollama/Qwen extraction with provider abstraction and citation validation.
6. Add deterministic promise drift detection and contextual interpretation.
7. Add evidence sufficiency assessments.
8. Add MapLibre geospatial visualization.
9. Add database-driven dashboard and reports.
10. Add human review, audit events, and community submissions.
11. Add integration tests and quality assurance.
12. Add Docker, CI, deployment, demo, and competition documentation.

### Git workflow
- Use a consistent development branch.
- For an empty repository, initialize the default branch as `main` and use `main` for initial Phase 0.
- For later feature phases, create a phase branch from `main` only if the repository policy or collaboration needs require one.
- Before every commit: inspect `git status` and `git diff`.
- Commit completed, verified milestones with meaningful messages.
- Push each completed phase to `origin`.
- Never force-push or overwrite another developer's work.

### Phase 0 acceptance
- Repository is organized and documented.
- Existing repository state is understood.
- Runtime versions are recorded.
- `.env.example`, `.gitignore`, README, and mandatory documentation exist.
- Development log is established.
- Git workflow is documented.
- Initial checks pass.
- Phase 0 commit is pushed.

## Phase 1 — Backend Foundation
- Create FastAPI application factory and API versioning.
- Add Pydantic settings and environment configuration.
- Configure PostgreSQL and SQLAlchemy.
- Create base models and initial schema.
- Configure Alembic.
- Add health endpoint and API documentation.
- Add backend tests.
- Verify database connectivity.

## Phase 2 — Frontend Foundation
- Create Next.js TypeScript application.
- Configure Tailwind CSS.
- Create reusable design system and responsive navigation.
- Create landing page and dashboard shell.
- Connect frontend health check to backend.
- Phase 2 complete: Next.js 16.5.3, TypeScript, Tailwind CSS 4, reusable components, responsive navigation, landing page, dashboard shell, health API client, loading/error/success states, Vitest tests, ESLint, and production build.

## Phase 3 — Project and Document Management
- Implement project CRUD APIs and UI.
- Implement secure document upload and validation.
- Implement PDF/TXT/DOCX extraction boundaries.
- Store document metadata, pages, and extracted text.
- Add processing statuses and error handling.
- Add tests.
- Approved Stage 1 decisions: project CRUD, basic search/status filter, actual PostgreSQL persistence, no authentication, single-user local prototype.
- Approved Stage 2 decisions: maximum upload 25 MB configurable, PDF/TXT/DOCX only, extension/MIME/signature/size validation, UUID stored filenames, SHA-256 storage, files outside public frontend directory.
- Approved Stage 3 decisions: PyMuPDF PDF page extraction, UTF-8/UTF-8-sig TXT form-feed splitting, python-docx paragraphs/tables one logical page, scanned PDF OCR unavailable warning.
- Approved Stage 4 decisions: synchronous processing, explicit statuses uploaded/processing/processed/processed_with_warning/failed, duplicate uploads permitted.
- Stage 3 implementation approved: synchronous PDF/TXT/DOCX extraction, extraction-run history, page-level provenance, retry, duplicate prevention, explicit re-extraction, frontend extraction controls/preview, and actual HTTP integration.
- Stage 3 corrections approved: genuine timeout process isolation, worker/supervisor verification, stale recovery, DOCX resource preflight, paragraph/table provenance, public error sanitization and migration 0004 safe downgrade.

## Phase 4 — LLM Integration
- Integrate Ollama and Qwen3.
- Add provider abstraction.
- Add structured extraction prompts and Pydantic validation.
- Add citation verification.
- Save reviewable commitments.
- Display extraction results and source citations.
- Phase 4 complete (Stages 4.1–4.5): local-only Ollama (`qwen3:4b`) provider abstraction, `/api/v1/health/llm`, bounded chunking over `DocumentPage` records, prompt-injection boundaries, strict Pydantic + deterministic unit/date validation, verified `DocumentPage` character-offset provenance, deduplication preserving distinct obligations, Alembic `20261230_0006` (`commitment_extraction_runs` + extended `commitments`), bounded `ThreadPoolExecutor` extraction jobs with concurrency/stale recovery, atomic persistence, human editing/review preserving immutable `ai_extraction_snapshot` + `Review`/`AuditEvent` trails, Next.js project overview/extraction/review/source-inspection UI + `/commitments` hub, mocked unit/API/UI tests, and live `qwen3:4b` + PostgreSQL + HTTP end-to-end verification.

## Phase 5 — Promise Drift Detection
- Add deterministic number, date, unit, and normalized-text comparison.
- Add contextual LLM interpretation.
- Store drift findings and classifications.
- Display citations and review status.

## Phase 6 — Evidence Verification
- Create evidence records and links.
- Assess activity, output, outcome, and long-term impact separately.
- Add evidence sufficiency classifications.
- Add source traceability and human-review status.

## Phase 7 — Geospatial Intelligence
- Validate and store coordinates.
- Add MapLibre project and evidence locations.
- Clearly label satellite integrations as unavailable until a real processing pipeline exists.

## Phase 8 — Accountability Dashboard and Reports
- Derive all metrics from database records.
- Add charts and filters.
- Add project-level dashboards.
- Generate downloadable reports with sources, limitations, and review status.

## Phase 9 — Human Review and Community Submissions
- Add review queue, decisions, comments, and audit events.
- Add English/Tamil submission interface.
- Add privacy-aware handling and private submitter data protection.

## Phase 10 — Integration and Quality Assurance
- Run backend, frontend, integration, and regression tests.
- Test uploads, AI extraction, numerical comparison, citations, persistence, and error handling.
- Fix critical and high-priority defects.

## Phase 11 — Deployment and Competition Readiness
- Add Docker configuration and deployment instructions.
- Add GitHub Actions CI.
- Add production environment guidance.
- Add demo walkthrough and synthetic dataset.
- Add known limitations and future scope.
