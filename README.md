# TerraTrace AI

TerraTrace AI is an evidence-assessment and environmental accountability platform for connecting environmental commitments, later reports, supporting evidence, and human review.

The project is being developed for the Unleash LLM Innovation Challenge — Edition 3, Theme T02: Climate & Environment.

> TerraTrace AI is an evidence-assessment tool, not an automated legal enforcement system. AI findings require source traceability and human review.

## Current status

Phase 3 Stage 2 — Secure document uploads is in progress. Project management remains complete.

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

### Backend foundation

```powershell
cd backend
python -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Copy the root `.env.example` to `.env` and replace placeholder values locally. Never commit `.env` or real credentials.

The health endpoints are:

- `GET /api/v1/health/live` — application liveness
- `GET /api/v1/health` — application and real PostgreSQL connection test

OpenAPI documentation is available at `/docs`, `/redoc`, and `/openapi.json`.

Database migrations are managed with Alembic:

```powershell
cd backend
.\\.venv\\Scripts\\alembic.exe upgrade head
```

Do not run migrations against an unknown database. Verify the target database and credentials before applying schema changes.

### Frontend foundation

```powershell
cd frontend
npm install
npm run dev
```

Create `frontend/.env.local` from `frontend/.env.example` when a backend URL other than `http://localhost:8000` is required.

Frontend verification:

```powershell
npm test
npm run lint
npm run build
```

The landing page is `/`, and the dashboard shell is `/dashboard`.

### Phase 3 Stage 1 project management

The current local prototype supports project create/list/detail/update/delete through FastAPI and PostgreSQL. Project list supports basic search and status filtering.

Authentication is not implemented in this phase. The current system is a single-user local prototype and is not safe for public deployment.

### Phase 3 Stage 2 document uploads

The upload API accepts PDF, TXT, and DOCX files up to the configured maximum. The backend validates extension, MIME type, content signature/container structure, UTF-8 TXT text, and size. Uploaded files are stored outside the public frontend directory with UUID-based filenames, SHA-256 hashes, and metadata persistence in PostgreSQL.

Upload configuration in root `.env`:

```text
UPLOAD_DIR=storage/uploads
MAX_UPLOAD_MB=25
ALLOWED_UPLOAD_EXTENSIONS=.pdf,.txt,.docx
```

`UPLOAD_DIR` may be absolute or relative to the repository root. Relative paths are resolved from the repository root. Keep upload storage outside `frontend/public`.

Frontend upload configuration:

```text
NEXT_PUBLIC_MAX_UPLOAD_MB=25
```

The project detail page displays documents for that project and provides file selection/upload with supported-format, maximum-size, uploading, success, error, and refreshed-list states. Upload stores the file and metadata only; text extraction and processing are not started.

### Phase 3 Stage 3 text extraction

The project document interface now supports synchronous PDF/TXT/DOCX extraction, extraction status, retry, explicit re-extraction, page/section preview, and extraction-run history. PDF extraction uses PyMuPDF page-by-page text. TXT uses UTF-8/UTF-8-sig and form-feed page splitting. DOCX uses python-docx paragraphs/tables in document order with a logical page 1 and paragraph/table source references.

Extraction settings:

```text
MAX_EXTRACTION_PAGES=1000
MAX_TEXT_PER_PAGE_CHARS=500000
MAX_TOTAL_TEXT_CHARS=5000000
EXTRACTION_TIMEOUT_SECONDS=120
```

Image-only PDF pages receive an OCR-unavailable warning. OCR is not performed. Encrypted, malformed, unsupported, or corrupted documents fail safely. Extraction runs retain history and successful runs remain available after explicit re-extraction.

### Stage 3 correction limits

Extraction uses a supervised child process with genuine timeout termination. Windows uses a verified Job Object lifecycle and process-start-time registry. Linux process groups are supported; macOS process containment is not currently verified. Hard power loss cannot guarantee cleanup. Startup cleanup protects registry entries whose worker or supervisor is still alive.

DOCX paragraph/table blocks retain paragraph/table source references. DOCX ZIP/XML preflight limits entries, decompressed sizes, compression ratios, DTD/entity declarations, duplicate entries and embedded executable/active content. These preflight checks do not control python-docx's internal XML parser.

## Safety and data labeling

Synthetic demonstration records must be explicitly labeled as synthetic. The application must never present synthetic records as actual government records or real environmental findings.
