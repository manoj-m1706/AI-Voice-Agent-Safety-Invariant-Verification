# VoiceGuard — AI Voice Agent Safety & Invariant Verification Platform

VoiceGuard is a deterministic-first validation and safety auditing platform for autonomous AI voice agents. Designed to audit workloads at a simulated scale of **100,000 calls/day**, it normalizes heterogeneous call transcripts, verifies behavioral, security, workflow, communication, and operational invariants with transcript-backed evidence, computes reproducible call-level risk scores, and records tamper-evident hash-chained audit logs.

## Key Features
- **Deterministic Invariant Engine (Pure Function)**: Evaluates 11 built-in invariants across `behavioral`, `security`, `workflow`, `communication`, and `operational` categories, plus runtime-extensible custom rules.
- **Evidence Traceability (`INV-004`)**: Every violation references verified transcript utterances or tool-invocation records; fabricated or ungrounded evidence is rejected.
- **Safety Floor Guarantees (`INV-002`, `INV-003`)**: Critical deterministic violations cannot be downgraded; incomplete or skipped evaluations are never marked `SAFE`.
- **Optional Local AI Evaluation**: Supports local Ollama (`http://localhost:11434`) for semantic analysis with prompt-injection delimiters, strict JSON validation, and deterministic-only fallback.
- **Multi-Tenant Isolation & Audit Trail (`INV-005`, `INV-006`)**: API-key and JWT Bearer authentication with tenant-scoped queries and SHA-256 hash-chained `AuditLog` persistence.
- **React Monitoring Dashboard**: Real-time KPIs, searchable/filterable call monitoring, highlighted transcript evidence, invariant toggles, analytics distributions, and JSON/CSV report exports.

## Architecture
- `src/voiceguard/ingestion/`: Payload validation (`validator.py`), transcript normalization (`normalizer.py`), and idempotent ingestion (`service.py`).
- `src/voiceguard/invariants/`: Extensible `InvariantRegistry` and built-in deterministic rules (`rules/builtin.py`).
- `src/voiceguard/evaluation/`: Pure deterministic runner (`deterministic.py`), evidence verifier (`evidence.py`), explainable scoring (`scoring.py`), optional Ollama semantic evaluator (`semantic.py`), and orchestrator (`engine.py`).
- `src/voiceguard/db/`: Portable SQLAlchemy 2.0 models (SQLite for local dev, PostgreSQL via `DATABASE_BACKEND=postgresql`), tenant-scoped repositories, and hash-chained `AuditLog`.
- `src/voiceguard/workers/`: `BoundedProcessingQueue` with configurable concurrency, exponential backoff retries, and dead-letter queue (DLQ).
- `src/voiceguard/api/`: Versioned FastAPI REST API (`/api/v1/calls`, `/invariants`, `/analytics/overview`, `/reports`, `/auth/token`, `/health`).
- `frontend/`: React 18 + Vite monitoring dashboard.

## Prerequisites
- Windows 11 (CPU-only, no GPU or paid API keys required)
- Python 3.12 (`uv` or `.venv`)
- Node.js 20+ (for React frontend)
- Docker Desktop (optional, for containerized deployment)

## Quick Start (One-Command Execution)
On a fresh clone (no `.env`, external DB, or API key required), run the end-to-end sample evaluation (initializes SQLite, ingests `sample_data/sample_calls.json`, evaluates all invariants, verifies the SHA-256 audit hash chain, and writes `reports/demo_summary.json` in ~4 seconds) using any of these single-command options:

```bash
# Option 1: Docker (isolated, self-contained container)
docker build -t voiceguard . && docker run --rm voiceguard python scripts/run_demo.py

# Option 2: Makefile (auto-uses `uv run --frozen` if uv is installed)
make run

# Option 3: Direct uv (cross-platform: Windows / Linux / macOS)
uv run --frozen python scripts/run_demo.py

# Option 4: Windows local .venv
.venv\Scripts\python.exe scripts\run_demo.py
```

## Running Backend & Frontend
### Backend (SQLite local mode)
```powershell
$env:DATABASE_BACKEND="sqlite"
$env:SQLITE_PATH="./data/voiceguard.db"
.venv\Scripts\uvicorn.exe voiceguard.main:app --host 127.0.0.1 --port 8000
```
### Frontend
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`. The dashboard authenticates using the local dev key (`vg-dev-tenant-a-key`).

## Running Tests & Benchmarks
```powershell
# Unit, integration, adversarial, and performance tests
.venv\Scripts\python.exe -m pytest tests/unit tests/integration tests/adversarial tests/performance

# Reproducible 100,000-call benchmark (seed=42)
.venv\Scripts\python.exe -u scripts\benchmark.py
```

## Docker Usage
```powershell
docker compose up --build
```
The container runs as non-root `appuser`, exposes port `8000`, and includes a `/health` check.

## API Overview
- `POST /api/v1/auth/token` — Exchange API key for JWT Bearer token
- `POST /api/v1/calls` & `POST /api/v1/calls/batch` — Idempotent call ingestion
- `GET /api/v1/calls`, `GET /api/v1/calls/{id}`, `GET /api/v1/calls/{id}/evaluation`
- `GET /api/v1/invariants`, `POST /api/v1/invariants`, `PATCH /api/v1/invariants/{id}`
- `GET /api/v1/analytics/overview`, `GET /api/v1/reports?format=json|csv`, `GET /api/v1/reports/{id}`
