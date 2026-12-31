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

## Phase 3 Stage 1 validation

- Backend project schema validation
- Project service CRUD against PostgreSQL
- Project list search/status filter
- Project update partial fields
- Project delete 404 behavior
- Backend full pytest
- Backend Ruff lint
- Backend Python compilation
- Frontend project API client tests
- Frontend Vitest suite
- Frontend ESLint
- Frontend production build
- Actual detached HTTP project CRUD
- Frontend project route HTTP probes
- Health/OpenAPI HTTP probes

## Phase 3 Stage 1 results

- Backend pytest: 16 passed in 1.22s.
- Project persistence test: 3 project tests passed in 1.04s.
- Backend Ruff lint passed.
- Backend Python compilation passed.
- Frontend Vitest: 11 passed in 3.06s across 6 files.
- Frontend ESLint passed.
- Frontend production build passed.
- Frontend build routes included `/projects`, `/projects/new`, partial-prerendered `/projects/[id]`, and `/projects/[id]/edit`.
- Actual HTTP create returned 201.
- Actual HTTP get returned 200.
- Actual HTTP list search/status returned one matching project.
- Actual HTTP patch returned 200 with updated name/status.
- Actual HTTP delete returned 204.
- Deleted project get returned 404.
- Frontend `/projects`, `/projects/new`, and `/projects/[id]` HTTP probes returned 200.
- Live health HTTP returned 200.
- Database health HTTP returned 200 with `SELECT 1 succeeded`.
- OpenAPI HTTP returned 200 and included project routes.
- PostgreSQL project count after test cleanup: 0.

## Phase 3 Stage 2 validation

- Backend upload validation for PDF/TXT/DOCX extension, MIME, signatures/container structure, UTF-8 text, and size.
- Valid PDF/TXT/DOCX upload persistence.
- SHA-256, UUID stored filename, original filename metadata, project association, and database metadata.
- Upload/list/detail API integration.
- Missing project, unsupported extension, MIME spoofing, invalid signature, oversized upload, path traversal, storage failure, database failure, and file cleanup.
- Temporary upload directories and test cleanup.
- Frontend file selection, unsupported/oversized feedback, upload success/failure, document list rendering, and API client behavior.
- Full backend pytest, Ruff lint, Ruff format check, Python compilation.
- Full frontend Vitest, ESLint, and production build.
- Actual HTTP PDF/TXT/DOCX upload, PostgreSQL metadata/files/hash verification, unsupported/oversized rejection, existing CRUD/health, and OpenAPI document routes.

## Phase 3 Stage 2 results

- Backend pytest: 25 passed in 3.62s.
- Frontend Vitest: 19 passed in 4.80s across 7 test files.
- Ruff lint passed.
- Ruff format check passed; 47 files already formatted.
- Python compilation passed.
- Frontend ESLint passed.
- Frontend production build passed.
- Actual HTTP create project returned 201.
- Actual HTTP PDF/TXT/DOCX uploads returned 201.
- DOCX follow-up actual HTTP upload used a valid ZIP with namespaced `[Content_Types].xml`, document content-type override, and WordprocessingML document root.
- Unsupported EXE upload returned 422.
- Oversized 26 MB PDF upload returned 413.
- Project document list returned 200 with 3 documents.
- Document detail returned 200.
- PostgreSQL document rows: 3.
- Database filename, project association, stored filename, MIME, size, SHA-256, status, and storage path verified.
- Independent SHA-256 hashes matched all 3 database hashes.
- DOCX XML validation parsed `[Content_Types].xml` and `word/document.xml`, required the document content-type override and WordprocessingML document root, and rejected suspicious fake XML.
- Stored files existed and were outside `frontend/public`.
- Project update/get/list returned 200; project delete returned 204.
- Database document count after project delete: 0.
- Temporary files and stored upload files were cleaned up.
- Live health returned 200, database health returned 200, OpenAPI returned 200.
- OpenAPI contained project-document upload/list and document-detail routes.
- PostgreSQL TCP preflight from the current shell was denied by the sandbox, but the full pytest suite and actual HTTP verifier ran outside the sandbox with user approval and connected to `terratrace_db`.

## Phase 3 Stage 3 results

- Backend pytest: 28 passed.
- Frontend Vitest: 21 passed.
- Ruff lint passed.
- Ruff format check passed.
- Python compilation passed.
- Frontend ESLint passed.
- Frontend production build passed.
- Actual HTTP PDF/TXT/DOCX upload and extraction: 201 upload, 200 extract.
- Duplicate extraction: 409.
- Explicit re-extraction: 200.
- Extraction history: 2 runs per document.
- Page provenance: PDF 1 page, TXT 2 form-feed pages, DOCX 1 logical page.
- PostgreSQL DB runs: 6; DB pages: 8.
- Project delete cascade cleaned test documents/runs/pages.
- Stored test files cleaned.
- Actual HTTP project delete: 204.
- Alembic current: `20261230_0004 (head)`.

## Phase 3 Stage 3 correction results

- Backend pytest: 35 passed in 16.03s.
- Frontend Vitest: 26 passed in 5.29s across 7 test files.
- Windows process lifecycle tests verified timeout cleanup and active-worker startup protection.
- Stale-run recovery tests verified stopped-worker recovery and retry.
- Late-result test verified recovered runs cannot be overwritten.
- DOCX malformed/resource tests added.
- Migration 0005 applied as `20261230_0005 (head)`.
- Migration 0005 downgrade to 0004 restored later.
- Migration 0004 downgrade with duplicate re-extraction page history was refused; Alembic remained at 0004 and schema was unchanged.
- Duplicate synthetic page history was cleaned after verification.

## Phase 4 validation

- Stage 4.1: Ollama config validation, local-only loopback URL enforcement, safe JSON parsing (`<think>`/code-fence removal, non-finite rejection), mocked Ollama health/timeout/missing-model/malformed-JSON/retry/input-limit unit tests, `/api/v1/health/llm` endpoint tests, and live `ollama serve` `qwen3:4b` structured JSON verification.
- Stage 4.2: Empty document, zero-commitment document, distinct-obligation preservation, deterministic unit normalization, strict calendar date vs. relative deadline separation, missing field null preservation, invalid/fabricated source rejection, long-document chunking/overlap/deduplication with multi-page provenance, partial/total chunk failure handling, and live `qwen3:4b` extraction with prompt-injection resistance.
- Stage 4.3: Alembic `20261230_0006` upgrade, downgrade to `20261230_0005`, and re-upgrade on PostgreSQL 18; end-to-end API + PostgreSQL integration tests (prerequisites `422`/`404`, `202 Accepted`, polling, duplicate `409`, explicit re-extraction preserving reviewed commitments, failed run zero-persistence + error sanitization + retry, concurrent `409`, stale run recovery, `PATCH` preserving `ai_extraction_snapshot`, `POST /review` creating `Review` and `AuditEvent`, multi-filter search, cascade cleanup).
- Stage 4.4: Frontend Vitest tests (API client, overview card, extraction polling/failure/retry, empty state, search/filter, source inspection, inline editing, approve/reject/needs_correction, error handling), ESLint, and Next.js production build.
- Stage 4.5: Full live integration against `ollama serve` (`qwen3:4b`), PostgreSQL 18 (`terratrace_db`), detached `uvicorn` FastAPI server, and detached `next start` frontend server.

## Phase 4 results

- Backend deterministic/PostgreSQL pytest (`tests/test_ollama_integration.py` opt-in skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `50 passed, 1 skipped` in 18.97s.
- Backend Ruff check: passed (`All checks passed!`).
- Backend Ruff format check: passed (`77 files already formatted`).
- Backend Python compilation (`python -m compileall -q app tests`): passed.
- Alembic migration `20261230_0006 (head)`: `upgrade head` -> `downgrade 20261230_0005` -> `upgrade head` succeeded cleanly on PostgreSQL 18.
- Live Ollama + PostgreSQL integration (`RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py`): `1 passed` in 17.81s (`qwen3:4b` extracted real verified commitments, ignored embedded prompt injection and completed baseline activity, persisted to PostgreSQL, edited, reviewed, and cascaded clean on project delete).
- Detached live HTTP end-to-end verification (`ollama serve` + `uvicorn` + `next start` + PostgreSQL 18):
  - Next.js HTTP `200` on `/`, `/dashboard`, `/projects`, `/commitments`.
  - CORS preflight `200` for `http://localhost:3000`.
  - `/api/v1/health/live` `200`, `/api/v1/health` `200`, `/api/v1/health/llm` `200`.
  - Full project -> TXT upload -> text extract -> AI extract (`202`) -> `completed` (`2` candidates) -> edit -> approve -> summary (`approved: 1`) -> project delete (`204`).
- Frontend Vitest: `33 passed` across `9` test files.
- Frontend ESLint: passed (`0` errors).
- Frontend production build (`next build`): passed (generated `/`, `/commitments`, `/dashboard`, `/projects`, `/projects/[id]`, `/projects/[id]/edit`, `/projects/new`).

## Phase 3 DOCX extraction failure repair validation

- Reproduced the exact failure on `TerraTrace_Sample_Environmental_Commitments (2).docx` (`3709e84e-6d60-4906-a05c-e19cc17c7218`): `DTD_ENTITY` regex in `docx_package_service.py` matched the prose word `"system"` (`"treatment system"`), raising `ValueError: DTD/entity declarations rejected in word/document.xml.`; `run_extraction_process` then caught and replaced that exception with `"Extraction process timeout or supervisor failure."`, causing `extraction_service.py` (`"timeout" in str(exc).lower()`) to misclassify it as `EXTRACTION_TIMEOUT`.
- Added regression tests covering DOCX prose containing `"system"` and `"public"`, real XML `<!DOCTYPE ...>` XXE rejection (`DOCX_VALIDATION_FAILED` + clean structured HTTP JSON error), preserved worker execution errors, fast Windows worker exit detection, supervisor startup/IPC errors, and temp-directory cleanup.
- Backend pytest: `55 passed, 1 skipped` (opt-in live Ollama test) in 40.89s; Ruff check, Ruff format check, and `python -m compileall -q app tests` passed.
- Frontend Vitest: `33 passed` across `9` files; ESLint and `next build` passed.
- Live Windows integration against existing project `fe535e26-6a66-4a93-8d0b-d3b297aed4c0` and `TerraTrace_Sample_Environmental_Commitments (2).docx` (`3709e84e-6d60-4906-a05c-e19cc17c7218`) over detached `uvicorn` + `next start` + local Ollama (`qwen3:4b`) + PostgreSQL 18:
  - `POST /api/v1/documents/3709e84e-6d60-4906-a05c-e19cc17c7218/extract` returned HTTP `200`, `status: "processed"`, extracted `24` paragraph pages (`page_number = 1`).
  - Explicit re-extraction (`?reextract=true`) returned HTTP `200`, `trigger_type: "explicit_reextract"`, bringing run history to `5` runs.
  - Frontend routes `/`, `/dashboard`, `/projects`, `/projects/fe535e26-6a66-4a93-8d0b-d3b297aed4c0`, and `/commitments` returned HTTP `200`.
  - Phase 4 `POST /api/v1/documents/3709e84e-6d60-4906-a05c-e19cc17c7218/commitments/extract` returned HTTP `202` and completed via `qwen3:4b` with `6` extracted commitments persisted (`pending_review`).
  - `RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py` passed (`1 passed` in 18.72s).

## Phase 5 validation (Stages 5.1–5.7)

- Stage 5.1: Alembic `20261230_0007` upgrade/downgrade/re-upgrade on PostgreSQL 18; `test_evidence_documents.py` covering document roles, reporting period validation, role filtering, metadata patch, unlocked delete, and `409 Conflict` lock protection; frontend document role/period/lock/delete UI tests.
- Stage 5.2: Alembic `20261230_0008` upgrade/downgrade/re-upgrade on PostgreSQL 18; `test_evidence_extraction.py` covering empty/zero evidence, `activity_reported` vs `evidence_submitted` vs `outcome_verified`, deterministic unit/date/period normalization, invalid `DocumentPage` source rejection, overlap deduplication preserving multi-source provenance, `422`/`409` prerequisite/concurrency guards, failed-run rollback & retry, `PATCH` immutable snapshot preservation, `EvidenceAssessment` + review transitions, and re-extraction preserving approved evidence; frontend `evidence-api.test.ts` and `project-evidence.test.tsx`.
- Stages 5.3–5.6: Alembic `20261230_0009` upgrade/downgrade/re-upgrade on PostgreSQL 18; `test_matching_and_drift.py` covering deterministic unit conversion (`acres -> hectares`, `saplings -> trees`, incompatible units), AI matching guardrails blocking self-reported activity overclaims, M:N linking, missed deadlines past due vs future deadlines, quantity shortfalls, concentration limit exceedance, conflicting same-period readings, periodic cadence gaps (`missing_periodic_report`), and authorized vs unverified `CommitmentAmendment` rules; `test_accountability_api.py` covering PostgreSQL persistence, LLM failure rollback + retry, `409` concurrency, manual match linking (`422` on pending commitments), finding confirmation/dismissal, amendment authorization preserving original `Commitment` benchmark, `reassessment_needed` & `?reassess=true` preserving verified decisions, and 5-state dashboard + timeline; frontend `accountability-api.test.ts` and `project-accountability.test.tsx`.
- Stage 5.7: Live Ollama (`qwen3:4b`) + PostgreSQL 18 + HTTP route integration covering full Phase 4–5 pipeline end-to-end.

## Phase 5 results

- Backend deterministic/PostgreSQL pytest (`pytest -v`, opt-in live Ollama tests skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `64 passed, 2 skipped` in 89.89s (includes post-audit regression coverage for DB health sanitization, prompt delimiter escaping, non-canonical rate/percent unit comparisons, undated bucket filtering, cross-category structural matching, differing evidence-tier deduplication, and conflicting finding-review guardrails).
- Backend live Ollama + PostgreSQL integration (`RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py` with local `ollama serve` on port `11434`): `2 passed` in 55.10s (`test_real_ollama_qwen3_end_to_end_extraction_edit_and_review` and `test_real_ollama_qwen3_phase5_evidence_matching_and_drift`).
- Backend Ruff format check (`104 files already formatted`), Ruff lint check (`All checks passed!`), and `python -m compileall -q app tests`: passed.
- Alembic migration verification on PostgreSQL 18:
  - Working DB (`public` schema): `20261230_0009 (head)` confirmed; pre-existing Phase 1–4 records intact (`2` projects, `4` documents, `48` document pages, `6` commitments).
  - Isolated schema (`mig_test_isolated_verify`, dropped after test): full chain `0001 -> 20261230_0009 (head) -> downgrade 20261230_0006 -> upgrade 20261230_0009 (head)` verified across all 17 tables, foreign keys, check constraints, and partial unique indexes without touching `public` schema data.
- Frontend Vitest (`npm test`): `42 passed` across `13` test files in 19.75s.
- Frontend ESLint (`npm run lint`): passed (`0` errors).
- Frontend production build (`npm run build`, Next.js 16.5.3 Turbopack): passed (routes `/`, `/accountability`, `/commitments`, `/dashboard`, `/evidence`, `/projects`, `/projects/[id]`, `/projects/[id]/accountability`, `/projects/[id]/edit`, `/projects/new`).
- Live HTTP end-to-end verification (`uvicorn` + `next start` + `ollama serve` `qwen3:4b` + PostgreSQL 18):
  - Verified `/api/v1/health/live` (`200`), `/api/v1/health` (`200`), `/api/v1/health/llm` (`200`), CORS preflight (`200`), synthetic project create (`201`), invalid `.exe` rejection (`422`), commitment + evidence uploads with SHA-256 verification (`201`), role filtering (`200`), text extraction (`200`), `qwen3:4b` commitment extraction (`202` -> `completed`, `2` commitments, prompt injection ignored) + approval (`200`), `qwen3:4b` evidence extraction (`202` -> `completed`, `3` items) + classification + assessment (`201`) + lock protection (`409 Conflict` on delete), `qwen3:4b` matching (`4` matches with explanations & citations), deterministic drift detection (`2` `potential_discrepancy` findings, `0` auto-confirmed), human review confirmation (`confirmed_discrepancy`) + dismissal (`dismissed`), project & global accountability dashboards (`200`), all `10` Next.js frontend routes returning HTTP `200`, and project deletion (`204` -> `404`) + verified teardown (`public` DB counts and `storage/uploads` restored cleanly to pre-test user state).

## Phase 5 implemented vs. tested vs. remaining limitations

- **Implemented & tested:** Document roles/reporting-period metadata and `409` referential lock protection (`20261230_0007`), bounded evidence extraction/classification/assessments (`20261230_0008`), M:N commitment-to-evidence matching, deterministic unit conversion and promise drift detection, formal vs. unverified commitment amendments (`20261230_0009`), human review & audit trails, reassessment workflows, and project/global accountability dashboards/routes.
- **Tested only via mocked unit/component suites:** Browser DOM interactions (via Vitest + React Testing Library) and frontend error/polling states; live HTTP checks verified HTTP `200` SSR/route serving and live API workflows end-to-end rather than headless browser UI automation.
- **Remaining limitations:** Single-user local prototype without authentication/RBAC; OCR unavailable for image-only PDFs; no vector/RAG semantic search or MapLibre spatial views yet; `/dashboard` retains the Phase 2 health overview shell while accountability summaries live on `/accountability` and `/projects/[id]/accountability`; duplicate uploads of identical reports for the same period/location can double-count cumulative quantities unless rejected by a human reviewer; strict verbatim quote provenance verification rejects LLM candidates that paraphrase or reorder source sentences (`rejected_candidates_count`); live Ollama tests require `ollama serve` listening locally on port `11434`.

## Phase 6 validation and results (Analytics & Geospatial Intelligence)

- Backend deterministic & PostgreSQL pytest (`pytest -v`, opt-in live Ollama skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `67 passed, 2 skipped` (`test_analytics_api.py` covering Phase 5 indicator parity, category/state/date/quarterly filters, `422`/`404` checks; `test_geospatial_api.py` covering Haversine math, paired finite WGS84 validation, cross-project FK IDOR guard, within-buffer vs outside-advisory-buffer alerts, human site verification + `AuditEvent`, evidence coordinate tagging/clearing, `ON DELETE SET NULL` document safety, RFC 7946 `FeatureCollection`, bbox/proximity filtering, and explicit satellite unavailability).
- Backend live Ollama + PostgreSQL integration (`RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py` with `ollama serve` on port `11434`): `2 passed` (`81.18s`).
- Backend Ruff format/lint checks and `python -m compileall -q app tests`: passed (`0` issues).
- Alembic migration verification on PostgreSQL 18:
  - Working DB (`public` schema): `20261230_0010 (head)` confirmed; pre-existing user records intact (`2` projects, `4` documents, `48` pages, `6` commitments).
  - Isolated schema (`mig_test_isolated_verify`, dropped cleanly): `0001 -> 20261230_0010 (head) -> downgrade 20261230_0009 -> upgrade 20261230_0010 (head)` verified across all `18` tables including `geospatial_sites` (`4` FKs, `5` indexes, `7` CHECK constraints).
- Frontend Vitest (`npm test`): `51 passed` across `15` test files (`phase6-api.test.ts`, `phase6-analytics-geospatial.test.tsx`, plus all Phase 1–5 suites).
- Frontend ESLint (`npm run lint`) and Next.js `16.5.3` Turbopack production build (`npm run build`): passed (`0` lint/TypeScript errors; built `/`, `/accountability`, `/analytics`, `/commitments`, `/dashboard`, `/evidence`, `/geospatial`, `/projects`, `/projects/new`, `/projects/[id]`, `/projects/[id]/accountability`, `/projects/[id]/edit`).
- Live HTTP end-to-end verification (`uvicorn` + `next start` + `ollama serve` `qwen3:4b` + PostgreSQL 18): verified `/api/v1/health/live`, `/api/v1/health`, `/api/v1/health/llm`, project coordinate rejection (`422`), document upload/extraction provenance, spatial site creation/review/buffer alerts, analytics Phase 5 indicator parity, GeoJSON & proximity queries, 10-thread concurrency HTTP reads (`200`), CORS/422 error sanitization, Next.js live HTTP `200` across `/dashboard`, `/analytics`, `/geospatial`, `/projects/{id}`, `/accountability`, and 100% synthetic record cleanup.
- **Phase 6 tested vs. remaining limitations:** Analytics/geospatial APIs, Postgres constraints, migrations, and React components/SVG fallback canvas are automated-tested; interactive WebGL MapLibre GL rendering (`maplibre-gl`) compiles in Next.js production bundles and gracefully delegates to the SVG coordinate viewport in jsdom/non-WebGL contexts; no interactive Chromium browser E2E suite was executed; satellite / NDVI remote-sensing pipelines remain unimplemented and explicitly report `"unavailable"`.

## Phase 7 validation and results (Reports & Stakeholder Communication)

- Backend deterministic & PostgreSQL pytest (`pytest -v`, opt-in live Ollama skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `70 passed, 2 skipped` (`test_reports_api.py` covering CSV formula injection defense, HTML XSS escaping, path-traversal filename guards, bilingual Tamil/English multipage PDF layout & PyMuPDF `Story` fallback, all 8 report types, snapshot immutability after post-v1 data edits, version regeneration `v1 -> v2`, Ollama unavailable fallback vs generated summary, `422`/`404`/`409` validation, failure artifact cleanup, sanitized public error messages, and `recover_orphaned_reports`).
- Backend live Ollama + PostgreSQL integration (`RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py` with local `ollama serve` on `11434`): `2 passed` (`63.93s`).
- Backend Ruff format/lint (`114 files left unchanged`, `All checks passed!`) and `python -m compileall -q app tests`: passed.
- Alembic migration verification on PostgreSQL 18:
  - Working DB (`public` schema): `20261230_0011 (head)` confirmed across `19` tables; pre-existing user records intact (`2` projects, `4` documents, `48` pages, `6` commitments).
  - Isolated schema (`mig_test_isolated_verify`, dropped cleanly): `0001 -> 20261230_0011 (head) -> downgrade 20261230_0010 -> upgrade 20261230_0011 (head)` verified cleanly.
- Frontend Vitest (`npm test`): `56 passed` across `17` test files (`reports-api.test.ts`, `reports-workspace.test.tsx`, plus all Phase 1–6 suites).
- Frontend ESLint (`npm run lint`) and Next.js `16.5.3` Turbopack production build (`npm run build`): passed (`0` lint/TypeScript errors; built `16` static/partial pages including `/reports`).
- Live HTTP end-to-end verification (`uvicorn` + `next start` + `ollama serve` `qwen3:4b` + PostgreSQL 18): verified EN comprehensive PDF (`2` pages, `chromium_skia` with verbatim project & document refs via `fitz`), CSV (`UTF-8 BOM`), JSON provenance, Tamil `v2` regeneration with live `qwen3:4b` AI summary (`3` pages, `சுற்றுச்சூழல்` extracted cleanly via `fitz`), history filters, `422`/`404` checks, Next.js HTTP `200` on `/reports`, `/dashboard`, `/analytics`, `/geospatial`, `/projects/{id}`, and 100% synthetic record + file cleanup (`storage/uploads` and `storage/reports` restored cleanly).

## Phase 8 validation and results (Authentication & Security)

- Backend deterministic, PostgreSQL & security pytest (`pytest -v`, opt-in live Ollama skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `75 passed, 2 skipped` (`51.19s`), integrating real JWT/session/RBAC authentication across all Phase 1–7 API tests plus `test_auth_and_security.py` covering registration (Argon2id `$argon2id$`, `extra="forbid"`, duplicate `409`), anti-enumeration login errors, HTTP-only cookie + `X-CSRF-Token` validation, JWT expiration/tampering/type mismatch checks, refresh token rotation + `token_family_id` reuse family revocation, immediate logout & session revocation invalidation, password change & single-use reset expiry/reuse prevention, brute-force lockout (`429`), per-IP + per-account sliding-window rate limiting (`429 Retry-After`), full 4-role RBAC + separation-of-duties (`project_owner` vs `reviewer` vs `stakeholder` vs `administrator`), anti-escalation membership guards, cross-project IDOR & document/report download authorization (`403`), last-active-administrator safety (`409`), parameterized SQLi safety, body size ceiling (`413`), path traversal rejection, audit logging without secret/token leakage, and production config guards.
- Backend live Ollama + PostgreSQL integration (`RUN_LIVE_OLLAMA_TESTS=1 pytest -v tests/test_ollama_integration.py` with local `ollama serve` on `11434`): `2 passed` (`47.43s`).
- Backend Ruff format/lint (`128 files`, `All checks passed!`) and `python -m compileall -q app tests`: passed.
- Alembic migration verification on PostgreSQL 18:
  - Working DB (`public` schema): `20261230_0012 (head)` confirmed (`roles: 4`, `permissions: 37`, `role_permissions: 87`), pre-existing user records intact (`2` projects, `4` documents, `48` pages, `6` commitments, `0` pre-existing users).
  - Isolated schema (`mig_test_isolated_verify`, dropped after verification): full `0001 -> 20261230_0012 (head) -> downgrade 20261230_0011 -> upgrade 20261230_0012 (head)` cycle verified cleanly with zero metadata diffs across Phase 8 tables.
- Frontend checks: `npx tsc --noEmit` (`0` errors), `npm run build` (Next.js `16.5.3` Turbopack, `23/23` routes built cleanly including `/login`, `/register`, `/forgot-password`, `/reset-password`, `/profile`, `/admin`, `/unauthorized`), `npm run lint` (`0` errors, `0` warnings), and `npm test` (`63 passed` across `18` test files including `phase8-auth.test.tsx` and CSRF/401-refresh checks in `api.test.ts`).
- Live HTTP end-to-end verification (`uvicorn` + Next.js `npm start` + PostgreSQL 18): booted administrator cleanly via `app.cli create-admin`, registered `project_owner`/`reviewer`/`stakeholder`/`outsider` accounts (`stakeholder` default), upgraded roles as admin, tested project creation, project member assignment, document upload & `GET /documents/{id}/download` with `nosniff`, separation-of-duties review enforcement (`403` owner vs `200` reviewer), stakeholder unapproved-evidence isolation (`403 -> 200`), report generation + PDF/CSV/JSON downloads, outsider cross-project denial (`403`), admin session revocation (`401` immediate + refresh blocked), logout invalidation (`401`), HTTP `200` + security headers across Next.js routes, and verified complete cleanup restoring baseline DB counts (`users: 0, projects: 2, documents: 4, commitments: 6, reports: 0`) and `storage/uploads` (`2` files).

## Phase 9 validation and results (Integration & Deployment)

- **Backend regression & Phase 9 tests (`backend/`):**
  - Ruff lint (`ruff check app tests`): passed (`All checks passed!`).
  - Ruff format check (`ruff format --check app tests`): passed (`130 files already formatted`).
  - Python compile (`python -m compileall -q app tests`): passed (`exit 0`).
  - Alembic host revision (`alembic current`): `20261230_0012 (head)`.
  - Full pytest suite (`pytest -v`, opt-in host live Ollama tests skipped without `RUN_LIVE_OLLAMA_TESTS=1`): `81 passed, 2 skipped, 1 warning in 47.00s` (includes 6 new tests in `tests/test_deployment_and_ops.py`: production validators + placeholder secret rejection + component `POSTGRES_*`/`REDIS_*` URL synthesis with special-character encoding, `/api/v1/health/ready` dependency + graceful Ollama-offline checks, Redis Lua sliding-window + adaptive fallback/fail-closed limiter, memory + controlled local SMTP server password-reset delivery with zero token logging, multi-worker startup recovery preserving recent sibling jobs, and Docker/Compose/Nginx hardening assertions).
- **Frontend regression & standalone build (`frontend/`):**
  - Vitest (`npm test`): `63 passed` across `18` test files (includes empty same-origin proxy base URL test in `src/lib/api.test.ts`).
  - TypeScript (`npx tsc --noEmit`): passed (`0` errors).
  - ESLint (`npm run lint`): passed (`0` errors, `0` warnings).
  - Production standalone build (`NEXT_PUBLIC_API_BASE_URL="" npm run build`, Next.js `16.5.3` Turbopack): passed (`24/24` routes including `/healthz`; `.next/standalone/server.js` verified present).
- **Shell & ops tooling validation:** `bash -n` passed on all 5 shell scripts (`docker/backend-entrypoint.sh`, `scripts/backup-postgres.sh`, `scripts/restore-postgres.sh`, `scripts/ollama-pull.sh`, `scripts/generate-self-signed-cert.sh`); `ruff check` and `py_compile` passed on `scripts/ops.py` and `tests/verify_docker_deployment.py`; `docker compose config -q` validated base, `prod`, and `gpu` overlays.
- **Full 12-stage live Docker Compose E2E (`tests/verify_docker_deployment.py`, isolated project, exited `0`):**
  1. Compose config validation + image builds (`terratrace-backend:local` `456 MB`, `terratrace-frontend:local` `334 MB`).
  2. `postgres:18-alpine` and `redis:8.4.10-alpine` (`--requirepass`, AOF) healthy on internal `terratrace_data` network.
  3. One-shot `migrate` service applied `0001 -> 20261230_0012 (head)` on fresh empty PostgreSQL 18 DB.
  4. `ollama/ollama:0.40.26` started healthy; exact `qwen3:4b` manifest + blobs loaded into persistent `ollama_models` volume and verified via `ollama list`.
  5. 2-worker FastAPI backend, standalone Next.js frontend, and `nginx:alpine-slim` reverse proxy all reached `healthy`.
  6. Verified non-root UIDs (`10001` on backend & frontend) and zero published host ports (`HostConfig.PortBindings`) on `postgres`, `redis`, `ollama`, `backend`, and `frontend`.
  7. Verified `/api/v1/health/live`, `/api/v1/health`, `/api/v1/health/ready` (`database`, `storage`, `redis`, and `llm` all `healthy` with `model_available=true`), `X-Request-ID`, security headers, and HTTP `200` on all `15` Next.js routes (`/`, `/login`, `/register`, `/forgot-password`, `/reset-password`, `/profile`, `/admin`, `/projects`, `/reports`, `/analytics`, `/geospatial`, `/dashboard`, `/commitments`, `/evidence`, `/accountability`) with zero leaked `localhost:8000` or `backend:8000`.
  8. Verified `docker compose exec backend python -m app.cli create-admin` using synthesized `DATABASE_URL`/`REDIS_URL`, stakeholder registration, cookie-based login (`HttpOnly` refresh cookie), CSRF `403` enforcement, role promotion, refresh-token rotation behind proxy, and Redis `terratrace:ratelimit:*` keys across workers.
  9. Verified full workflow through Nginx proxy: project creation, member assignment, TXT upload/text extraction/download integrity, outsider `403` isolation, live CPU-mode `qwen3:4b` commitment extraction (`candidates=1`) + separation-of-duties review (`403` owner vs `200` reviewer), live `qwen3:4b` evidence extraction (`candidates=1`) + approval, live `qwen3:4b` accountability analysis (`matches=1, findings=1`), bilingual Tamil PDF (`4` pages, `63700` bytes) + CSV (`UTF-8 BOM`) + JSON downloads, logout invalidation (`401`), and rotated refresh-token replay rejection (`401`).
  10. Verified database & file storage persistence across `--force-recreate` of `backend`/`frontend` and restarts of `postgres`/`redis`/`proxy`.
  11. Verified `scripts/ops.py backup` (`pg_dump -Fc`, `.sha256` sidecar, `pg_restore --list`) and isolated `scripts/ops.py restore` into `terratrace_restore_verify` with matching table counts.
  12. Verified fresh production backend container refuses weak `SECRET_KEY`, and verified `docker-compose.prod.yml` HTTPS overlay (self-signed staging cert): HTTP→HTTPS `301` redirect, TLS `/api/v1/health/ready` `200`, exactly one `Strict-Transport-Security` header, `/docs` `404`, and `Secure` attribute on all auth cookies.
- **Note on earlier caught defects fixed prior to final pass:**
  - `docker/backend.Dockerfile` pip install timed out while sharing bandwidth with the 3.5 GB Ollama image pull → added `--default-timeout=120 --retries 5`.
  - `tests/verify_docker_deployment.py` `docker compose port` returned false positive on exposed-only internal ports → switched to authoritative `HostConfig.PortBindings` inspection.
  - `docker compose exec backend python -m app.cli create-admin` bypassed shell entrypoint → moved component `POSTGRES_*`/`REDIS_*` URL synthesis (`quote_plus`) into `app/core/config.py` `Settings`, then rebuilt and reran all 12 E2E stages to `exit 0`.
  - Cosmetic print key in `tests/verify_docker_deployment.py` updated from `pdf_renderer` to `pdf_renderer_engine` after `task-498` (no runtime code changed).
- **Verified vs. infrastructure-dependent:** All container/proxy/TLS/Redis/backup/SMTP-test-sink checks executed live; CA-signed TLS certificates, public DNS, real production SMTP relays, off-host backup retention jobs, centralized log aggregation, and NVIDIA GPU runtime remain target-environment prerequisites.

## Phase 10 validation and results (Final Refinement & `v1.0.0` Release)

- **Backend checks & regression suite (`backend/`):**
  - Ruff lint (`ruff check app tests`): passed (`All checks passed!`).
  - Ruff format check (`ruff format --check app tests`): passed (`131 files already formatted`).
  - Python compile (`python -m compileall -q app tests`): passed (`exit 0`).
  - Alembic host revision (`alembic current`): `20261230_0012 (head)`.
  - Full pytest suite (`pytest -v`, opt-in host live Ollama tests skipped without `RUN_LIVE_OLLAMA_TESTS=1`): **`88 passed, 2 skipped, 1 warning in 53.81s`** (+7 new Phase 10 regression tests: `test_analytics_missed_reporting_periods_parity` + 6 tests in `test_phase10_release.py` covering `1.0.0` default version, updated EN/TA RBAC disclaimers, and `resolve_download_artifact` null-byte/dot-segment rejection).
- **Frontend checks & standalone build (`frontend/`):**
  - TypeScript (`npx tsc --noEmit`): passed (`0` errors).
  - ESLint (`npm run lint`): passed (`0` errors, `0` warnings).
  - Vitest (`npm test`): **`67 passed` across `19` test files** (+4 new tests in `phase10-accessibility.test.tsx`: `DashboardShell` skip link/main landmark/`aria-expanded`/Escape, `GeospatialMapViewer` legend & keyboard SVG marker selection, `ReportsWorkspace` inline delete confirm/cancel, `ProjectDetailPage` inline `alertdialog` replacing `window.confirm`).
  - Standalone production build (`NEXT_PUBLIC_API_BASE_URL="" npm run build`, Next.js `16.5.3` Turbopack): passed (`24/24` routes including `/healthz`).
  - Dependency audit (`npm audit --omit=dev`): **`found 0 vulnerabilities`** (note: full dev audit flags 5 advisories in Vitest 3.x dev-only test runner packages; not included in production runtime image). `pip-audit` was not installed in this environment.
- **Full 10-stage Phase 10 Docker Compose & User Journeys A–D E2E (`tests/verify_phase10_e2e.py`, isolated project, exit `0`):**
  1. Validated `docker-compose.yml`, `docker-compose.prod.yml`, and `docker-compose.gpu.yml`; built `v1.0.0` `terratrace-backend:local` & `terratrace-frontend:local`.
  2. Started PostgreSQL `18.7`, Redis `8.4.10` (`--requirepass`, AOF), ran one-shot `migrate` (`0001 -> 20261230_0012`), started Ollama `0.40.26` with `qwen3:4b` (CPU).
  3. Started 2-worker backend, standalone frontend, and Nginx reverse proxy; all reached `healthy`.
  4. Verified `/api/v1/health` `application.version == "1.0.0"`, `/api/v1/health/ready` `ready` (`model_available: true`), non-root UIDs, zero published internal ports, landing page **`Tracing Promises.`** (`Tracking Promises.` absent), and HTTP `200` on all remaining `14` Next.js routes with zero leaked `localhost:8000` / `backend:8000`.
  5. **User Journey D (Admin bootstrap & setup):** CLI `create-admin`, stakeholder self-registration, login + CSRF, role promotions (`project_owner`, `reviewer`).
  6. **User Journey A (Project Owner):** project creation with coordinates, reviewer & stakeholder assignment, EC document upload & extraction, live CPU `qwen3:4b` commitment extraction (`count=1`), owner self-review denied (`403`), stakeholder pending isolation confirmed, monitoring report upload & extraction, live CPU `qwen3:4b` evidence extraction (`count=1`).
  7. **User Journey B (Reviewer) & Bilingual Reports:** approved commitment & evidence, verified `reviews` audit history, separation-of-duties denials (`403` on project create/delete & `/api/v1/admin/users`), accountability analysis + finding review, analytics indicator parity & geospatial satellite `unavailable`, and **EN PDF (`52,896` B) / CSV (`4,400` B) + TA PDF (`64,720` B) / CSV (`5,271` B) + JSON** downloads (`RBAC` present, stale single-user/Phase 8 disclaimers absent, **`Tracing Promises. Verifying Impact.`** confirmed inside rendered EN PDF via `fitz`).
  8. **User Journey C (Stakeholder):** assigned project read, approved-only commitments & evidence & completed EN PDF download (`200`), unauthorized operations denied (`403`: create/delete project, upload doc, review, `/api/v1/admin/users`), outsider denied (`403`: project & TA PDF).
  9. **User Journey D (Admin lifecycle):** deactivated stakeholder (login blocked), reactivated, re-logged in, inspected active sessions, revoked session (immediate `401` on `/api/v1/auth/me`), verified `30` immutable audit events across `10` event types (`auth.account_activated`, `auth.account_deactivated`, `auth.cli_admin_created`, `auth.login_failed`, `auth.login_success`, `auth.project_member_updated`, `auth.register`, `auth.roles_updated`, `auth.session_revoked`, `auth.unauthorized_access`).
  10. Verified `scripts/ops.py` backup + `.sha256` + isolated restore (`1|2|2`), production HTTPS overlay (`301`, TLS `/api/v1/health/ready` `200`, single HSTS header, `/docs` `404`, `Secure` cookies), weak-secret refusal, and clean teardown (zero leftover `terratrace` containers/volumes/networks; host DB & `storage/uploads` intact).
- **Honest testing gap:** Playwright is **not installed** in this environment; interactive browser UI flows were tested via Vitest + React Testing Library and live API/SSR checks rather than automated Playwright browser sessions.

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
