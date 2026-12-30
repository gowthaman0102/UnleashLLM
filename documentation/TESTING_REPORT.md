# TerraTrace AI — Testing Report

## Current state

No application tests exist yet. Phase 0 validation is repository and documentation focused.

## Phase 0 validation

- Verify target remote is accessible.
- Verify target remote is empty.
- Verify workspace is a clean Git clone.
- Verify branch and working-tree status.
- Verify runtime versions.
- Verify required Phase 0 files exist.
- Review Git diff.
- Commit and push Phase 0.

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
