# VoiceGuard — Technical Submission

**Submission Header:** 4.AI Voice Agent Safety & Invariant Verification Platform  
**Candidate Name:** Maturu Mani Venkata Sai Rama Manoj  
**Institution & Roll Identifier:** Vellore Institute Of Technology - Andhra Pradesh| 23BCE9809 
**GitHub Repository Link:** https://github.com/manoj-m1706/AI-Voice-Agent-Safety-Invariant-Verification  
**Target Commit Hash:** d7b00291b905042369b004f1a03bc03330963e96  

## 1. Problem Definition
Autonomous AI voice agents in support, financial, and healthcare workflows can violate safety, security, and business rules—leaking PII/credentials, invoking unauthorized tools, omitting disclosures, contradicting prior turns, or falsely claiming failed actions succeeded. Relying solely on an LLM judge is slow, non-deterministic, and vulnerable to prompt injection. VoiceGuard provides a deterministic-first, evidence-backed invariant verification platform capable of auditing 100,000 calls/day (~1.16 calls/sec average) on CPU-only hardware without paid APIs.

## 2. Solution Approach
VoiceGuard separates formal rule verification from optional semantic analysis:
1. **Transcript Normalization**: Heterogeneous payloads (`conversation_transcript` or `user_messages`/`agent_responses`) map to canonical speaker roles (`agent`, `user`, `system`, `unknown`), sequence indices, and UTC timestamps while preserving raw payloads and SHA-256 hashes.
2. **Deterministic Invariant Engine**: A pure, side-effect-free pipeline checks 11 built-in invariants across five categories (`behavioral`, `security`, `workflow`, `communication`, `operational`) plus runtime-registered custom rules.
3. **Explainable Risk Scoring**: Explicit weights (`CRITICAL=45`, `HIGH=25`, `MEDIUM=12`, `LOW=5`, `INFO=1`, capped at `100`) produce reproducible risk scores and levels (`minimal` to `critical`).
4. **Optional Local AI**: When enabled, local Ollama analyzes untrusted transcripts inside `<UNTRUSTED_TRANSCRIPT>` delimiters, validates strict JSON output, verifies cited evidence, and falls back gracefully when unavailable.

## 3. UI
A responsive React 18 + Vite dashboard (`frontend/`) wired to `/api/v1/*` with zero hardcoded stats:
- **Overview**: Live KPIs (total, evaluated, safe, unsafe, failed, pending, violation rate), latency metrics, and audit hash-chain status.
- **Call Monitoring & Details**: Searchable, filterable, paginated call table with a detail inspector highlighting flagged utterances, explanations, and per-call JSON export.
- **Invariant Management**: Category/severity/version table with live enable/disable controls (`PATCH /api/v1/invariants/{id}`).
- **Analytics & Reports**: Category/risk distributions and downloadable JSON/CSV audit reports.

## 4. Architecture
Modular layered architecture under `src/voiceguard/`:
- `api/`: FastAPI + Pydantic routes, JWT/API-key auth, RBAC
- `ingestion/`: `CallValidator`, `TranscriptNormalizer`, idempotent `IngestionService`
- `invariants/`: Extensible `InvariantRegistry`, `InvariantDefinition`, `builtin.py`
- `evaluation/`: `DeterministicEvaluator`, `EvidenceVerifier`, `SemanticEvaluator`, `EvaluationEngine`, `scoring.py`
- `workers/`: `BoundedProcessingQueue` with configurable concurrency, exponential backoff retries, and DLQ
- `db/`: Portable SQLAlchemy 2.0 models (local SQLite WAL and production PostgreSQL), tenant-scoped repositories, SHA-256 hash-chained `AuditLog`

## 5. Invariants, Concurrency and Edge Conditions
Core system invariants enforced structurally:
- **INV-001 (No Duplicates)**: UUIDv5 idempotency keys + unique DB constraint (`calls.idempotency_key`).
- **INV-002 (Critical Freeze)**: AI findings are advisory and cannot downgrade/remove critical deterministic violations.
- **INV-003 (Incomplete != SAFE)**: Empty transcripts or skipped/failed checks force `INCOMPLETE` status and a minimum risk floor of 50.0.
- **INV-004 (Evidence Traceability)**: Every `EvidenceItem` is verified against `NormalizedCall`; hallucinated AI references are discarded.
- **INV-005 (Tenant Isolation)**: Tenant IDs come exclusively from verified JWT/API-key principals, never client payloads.
- **INV-006 (Audit Integrity)**: Evaluations append to a SHA-256 hash-chained `AuditLog`, verified via `verify_audit_chain()`.
- **Concurrency**: `BoundedProcessingQueue` bounds memory, retries transient errors, and routes permanent failures to the DLQ.

## 6. Empirical Benchmarks
Measured on Windows 11 (Python 3.12.4, CPU-only) using `scripts/benchmark.py` (seed=42, synthetic calls varying in length, tools, and violations):
- **Full 100,000-call simulation (4 workers, deterministic)**: **22.152s** wall time, **4,514.2 calls/sec**, avg **0.2124 ms**, P50 **0.1892 ms**, P95 **0.3828 ms**, P99 **0.509 ms**, max **3.7655 ms**, **0.0%** failure rate, **34,198** violations detected.
- **10,000-call scaling (`tracemalloc`)**: 1 worker = **1,321.74 calls/sec** (1.13 MB); 4 workers = **1,466.98 calls/sec** (1.13 MB); 8 workers = **2,389.86 calls/sec** (1.13 MB).
- **AI-enabled fallback (5,000 calls, Ollama offline)**: **2,441.9 calls/sec**, **0.0%** failure rate.
- **Test suite**: **82/82 tests passing** (unit, integration, adversarial, performance), **85.98%** coverage.

## 7. Trade-offs and Scalability
- **SQLite vs. PostgreSQL**: SQLite WAL enables zero-dependency local execution; PostgreSQL (`DATABASE_BACKEND=postgresql`) is recommended at 10x multi-node scale for concurrent writes and DB-level RLS.
- **Audit Chaining**: Application hash chaining detects partial tampering; production deployments should also ship logs to WORM storage.
- **CPU-only Throughput**: Deterministic evaluation (4,514 calls/sec) exceeds the 1.16 calls/sec daily average by >3,800x; per-call LLM inference should be sampled.
- **Docker & Frontend**: `frontend` (`vite build`, 399 ms) and local backend (`/health`, `/auth/token` 200) are verified. Docker Desktop (`29.10.1`) is running, but `docker build` failed pulling `ghcr.io/astral-sh/uv:latest` (`x509: certificate signed by unknown authority` from local HTTPS proxy).

## 8. AI Assistance Audit Log
- **Tools Used**: Antigravity (Gemini) for scaffolding, test generation, and documentation.
- **Flawed AI Assumption & Fix**: Initial scaffolded `AuditLog.id` used `BigInteger` without `.with_variant(Integer, "sqlite")`, causing `NOT NULL constraint failed: audit_log.id` on SQLite because SQLite only auto-increments `INTEGER PRIMARY KEY`. Also `Settings` used `case_sensitive=True` with lowercase fields, ignoring uppercase env vars (`APP_ENV`). Diagnosed via `pytest` failures and fixed in `models.py` and `config.py`.
- **Verification**: Verified with `pytest` (82/82 passing), `scripts/run_demo.py`, and `scripts/benchmark.py`.
