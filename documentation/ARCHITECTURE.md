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
