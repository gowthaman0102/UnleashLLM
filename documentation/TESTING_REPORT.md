# TerraTrace AI — Testing Report

## Current state

Phase 1 backend unit tests exist and pass without an active LLM or database.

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

- 10 backend unit tests passed.
- Ruff lint passed.
- Ruff format check passed.
- Python compilation passed.
- OpenAPI contains `/api/v1/health` and `/api/v1/health/live`.
- Offline Alembic SQL generation completed and produced the initial schema.
- Actual PostgreSQL connection test reached the server and returned `FATAL: password authentication failed for user "terratrace"` when the placeholder URL was used.
- Actual database health returned 503 with `connection_tested: true` when the server was unavailable and permission denied by the sandbox.
- FastAPI HTTP server start was attempted with Uvicorn, but the current shell did not expose a listener and HTTP curl could not connect.
- Existing database names remain unverified because the user did not provide actual PostgreSQL credentials or an actual database URL.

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
