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

Phase 1 provides the FastAPI/PostgreSQL foundation and initial migration. Phase 2 adds the Next.js/TypeScript/Tailwind frontend foundation, responsive navigation, landing page, dashboard shell, reusable design system, and backend health API client.
