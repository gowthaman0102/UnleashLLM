# TerraTrace AI

TerraTrace AI is an evidence-assessment and environmental accountability platform for connecting environmental commitments, later reports, supporting evidence, and human review.

The project is being developed for the Unleash LLM Innovation Challenge — Edition 3, Theme T02: Climate & Environment.

> TerraTrace AI is an evidence-assessment tool, not an automated legal enforcement system. AI findings require source traceability and human review.

## Current status

Phase 0 — Repository inspection and engineering plan is in progress. The target GitHub repository was empty, so the current workspace is a clean clone and is being prepared for controlled development.

## Planned architecture

- Frontend: Next.js, TypeScript, Tailwind CSS, Recharts, MapLibre
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic, Psycopg
- Database: PostgreSQL, with pgvector introduced when semantic retrieval is implemented
- Document processing: PyMuPDF, DOCX extraction, optional OCR service boundary
- AI: Qwen3 through Ollama with a replaceable provider abstraction
- Authentication: prototype-appropriate authentication and role-based access
- Deployment: Docker, Docker Compose, GitHub Actions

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

Setup instructions will be expanded in Phase 1 and Phase 2. Until then, use `.env.example` as the configuration reference and do not commit real secrets.

## Safety and data labeling

Synthetic demonstration records must be explicitly labeled as synthetic. The application must never present synthetic records as actual government records or real environmental findings.
