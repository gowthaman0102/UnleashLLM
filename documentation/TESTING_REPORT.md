# TerraTrace AI — Testing Report

## Current state

Phase 1 backend unit tests exist and pass without an active LLM. PostgreSQL and migration integration have been verified against `terratrace_db`.

## Phase 0 validation

- Verify target remote is accessible.
- Verify target remote is empty.
- Verify workspace is a clean Git clone.
- Verify branch and working-tree status.
- Verify runtime versions.
- Verify required Phase 0 files exist.
- Review Git diff.
- Commit and push Phase 0.

## Phase 1 validation

- Backend dependency installation in `backend/.venv`
- Python syntax compilation
- Pytest unit tests
- Ruff lint
- Ruff format check
- OpenAPI path verification
- Liveness function test
- Database health success/failure unit tests
- Offline Alembic SQL generation
- Actual PostgreSQL connection test
- FastAPI HTTP server start attempt

## Phase 1 results

- 13 backend unit tests passed in 1.07s.
- Ruff lint passed.
- Ruff format check passed; 37 files already formatted.
- Python compilation passed.
- Git diff check passed.
- OpenAPI contains `/api/v1/health` and `/api/v1/health/live`.
- Offline Alembic SQL generation completed and produced the initial schema.
- Fresh-process SQLAlchemy query returned `current_database=terratrace_db`, `current_user=terratrace`, and server version present.
- Existing application engine connection test succeeded.
- Repository-root Alembic `current` returned `20261230_0001 (head)`.
- `alembic_version` returned `20261230_0001`.
- Public table list contained 11 tables: `alembic_version` plus 10 TerraTrace tables.
- 7 migration indexes were verified.
- 110 constraints were verified.
- FastAPI HTTP server start was attempted with both `python -m uvicorn` and `uvicorn.exe`.
- Current-shell Uvicorn processes remained alive without startup output and did not expose port 8000.
- Current-shell curl returned `STATUS=000` and connection refused because the sandbox blocked local HTTP access.
- Detached Uvicorn server outside the sandbox started successfully and reported `Application startup complete` and `Uvicorn running on http://127.0.0.1:8000`.
- Detached HTTP client outside the sandbox returned live health `STATUS=200` with `{"status":"ok","application":{"name":"TerraTrace AI","version":"0.1.0","environment":"development"}}`.
- Detached HTTP client returned database health `STATUS=200` with `{"status":"healthy","application":{"name":"TerraTrace AI","version":"0.1.0","environment":"development"},"database":{"status":"healthy","backend":"postgresql","connection_tested":true,"detail":"SELECT 1 succeeded."}}`.
- Detached HTTP client returned OpenAPI `STATUS=200` with OpenAPI 3.1.0 and health paths.
- Actual HTTP health and OpenAPI acceptance passed.

## Phase 2 validation

- Frontend dependency installation
- Frontend Vitest suite
- Frontend ESLint
- Frontend production build
- Landing page HTTP request
- Dashboard HTTP request
- Backend CORS preflight
- API client unit tests
- Health status loading/error/success tests
- Responsive navigation toggle test
- Landing page and dashboard rendering tests

## Phase 2 results

- 9 frontend Vitest tests passed in 4.41s across 5 test files.
- Frontend ESLint passed.
- Frontend production build passed.
- Next.js route output contained `/` and `/dashboard`.
- Landing page detached HTTP probe returned `STATUS=200`.
- Dashboard detached HTTP probe returned `STATUS=200`.
- Backend CORS preflight from `http://localhost:3000` returned `200` with `access-control-allow-origin: http://localhost:3000`.
- Backend live health HTTP returned `200`.
- Backend database health HTTP returned `200` with `connection_tested:true` and `SELECT 1 succeeded`.
- OpenAPI HTTP returned `200`.
- Production dependency audit returned 0 vulnerabilities.
- Full dependency audit reported 5 dev-tool vulnerabilities in Vitest/jsdom/tinypool/parse5; these do not affect production dependencies and are documented as remaining dev-tool risk.

## Planned test layers

1. Backend unit tests for deterministic business logic.
2. Backend API tests for project, document, extraction, drift, evidence, review, and report endpoints.
3. Database integration tests for persistence and migrations.
4. Frontend component and page tests.
5. Cross-service integration tests for complete workflows.
6. Actual Ollama integration tests, kept separate from ordinary unit tests.
7. File upload and extraction tests.
8. Numerical comparison and citation tests.
9. Responsive layout and accessibility checks.
10. Build, lint, and CI checks.
