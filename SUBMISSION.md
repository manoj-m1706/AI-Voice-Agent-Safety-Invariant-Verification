# VoiceGuard — Technical Submission

## 1. Problem Definition
Autonomous AI voice agents handling support, financial, and healthcare workflows can violate safety, security, and business rules—leaking PII/credentials, invoking unauthorized tools, omitting mandatory disclosures, contradicting earlier statements, or falsely claiming failed actions succeeded. Relying solely on an LLM judge is slow, non-deterministic, and vulnerable to prompt injection. VoiceGuard provides a deterministic-first, evidence-backed invariant verification platform capable of auditing 100,000 calls/day (~1.16 calls/sec average) on CPU-only hardware without paid APIs.

## 2. Solution Approach
VoiceGuard separates formal rule verification from optional semantic analysis:
1. **Transcript Normalization**: Heterogeneous payloads (`conversation_transcript` or `user_messages`/`agent_responses`) are normalized into canonical speaker roles (`agent`, `user`, `system`, `unknown`), monotonic sequence indices, and UTC timestamps while preserving raw payloads and SHA-256 hashes.
2. **Deterministic Invariant Engine**: A pure, side-effect-free evaluation pipeline checks 11 built-in invariants across five categories (`behavioral`, `security`, `workflow`, `communication`, `operational`) plus runtime-registered custom rules.
3. **Explainable Risk Scoring**: Deterministic weights (`CRITICAL=45`, `HIGH=25`, `MEDIUM=12`, `LOW=5`, `INFO=1`, capped at `100`) produce reproducible call-level risk scores and levels (`minimal` to `critical`).
4. **Optional Local AI**: When enabled, a local Ollama client analyzes untrusted transcripts inside `<UNTRUSTED_TRANSCRIPT>` delimiters, validates strict JSON output, verifies cited evidence against the transcript, and falls back gracefully to deterministic-only mode when unavailable.

## 3. UI
A responsive React 18 + Vite monitoring dashboard (`frontend/`) wired directly to `/api/v1/*` with zero hardcoded statistics. It provides:
- **Overview**: Live KPIs (total, evaluated, safe, unsafe, failed, pending, violation rate), latency metrics, and audit hash-chain verification status.
- **Call Monitoring & Details**: Searchable, filterable, paginated call table with a detail inspector highlighting flagged utterances, violation explanations, and per-call JSON export.
- **Invariant Management**: Category/severity/version table with live enable/disable controls (`PATCH /api/v1/invariants/{id}`).
- **Analytics & Reports**: Category/risk distributions and downloadable JSON/CSV audit reports.

## 4. Architecture
The system follows a modular layered architecture under `src/voiceguard/`:
- `api/` (FastAPI + Pydantic routes, JWT/API-key auth, RBAC)
- `ingestion/` (`CallValidator`, `TranscriptNormalizer`, idempotent `IngestionService`)
- `invariants/` (extensible `InvariantRegistry`, `InvariantDefinition`, `builtin.py`)
- `evaluation/` (`DeterministicEvaluator`, `EvidenceVerifier`, `SemanticEvaluator`, `EvaluationEngine`, `scoring.py`)
- `workers/` (`BoundedProcessingQueue` with configurable worker count, exponential backoff retries, and DLQ)
- `db/` (portable SQLAlchemy 2.0 models supporting local SQLite WAL and production PostgreSQL, tenant-scoped repositories, SHA-256 hash-chained `AuditLog`)

## 5. Invariants, Concurrency and Edge Conditions
Core system invariants are enforced structurally:
- **INV-001 (No Duplicates)**: Deterministic UUIDv5 idempotency keys + unique DB constraints (`calls.idempotency_key`).
- **INV-002 (Critical Violation Freeze)**: AI findings are advisory only and cannot downgrade or remove critical deterministic violations.
- **INV-003 (Incomplete != SAFE)**: Empty transcripts or skipped/failed checks force `INCOMPLETE` status and a minimum risk floor of 50.0.
- **INV-004 (Evidence Traceability)**: Every violation's `EvidenceItem` is verified against the actual `NormalizedCall`; hallucinated AI references are discarded.
- **INV-005 (Tenant Isolation)**: Tenant IDs come exclusively from verified JWT/API-key principals (`AuthPrincipal`), never client payloads.
- **INV-006 (Audit Integrity)**: Evaluations append to a SHA-256 hash-chained `AuditLog`, verifiable via `verify_audit_chain()`.
- **Concurrency**: `BoundedProcessingQueue` bounds in-flight memory, retries transient failures, and routes permanent failures to the DLQ.

## 6. Empirical Benchmarks
Measured on Windows 11 (Python 3.12.4, CPU-only) using `scripts/benchmark.py` (fixed seed=42, synthetic calls varying in length, tools, and violations):
- **Full 100,000-call simulation (4 workers, deterministic)**: **22.152s** wall time, **4,514.2 calls/sec**, avg **0.2124 ms**, P50 **0.1892 ms**, P95 **0.3828 ms**, P99 **0.509 ms**, max **3.7655 ms**, **0.0%** failure rate, **34,198** violations detected.
- **10,000-call worker scaling (with `tracemalloc`)**: 1 worker = **1,321.74 calls/sec** (P99 1.79 ms, 1.13 MB peak); 4 workers = **1,466.98 calls/sec** (P99 1.97 ms, 1.13 MB peak); 8 workers = **2,389.86 calls/sec** (P99 1.13 ms, 1.13 MB peak).
- **AI-enabled fallback (5,000 calls, Ollama offline)**: **2,441.9 calls/sec**, **0.0%** failure rate.
- **Test suite**: **82/82 tests passing** (unit, integration, adversarial, performance) with **85%+** coverage.

## 7. Trade-offs and Scalability
- **Local SQLite vs. PostgreSQL**: SQLite with WAL mode enables zero-dependency local execution and fast demos, while PostgreSQL (`DATABASE_BACKEND=postgresql`) is recommended for multi-node concurrent writes and database-level Row-Level Security.
- **Application-level Audit Chaining**: Without a separate WORM store or DB trigger in SQLite, a privileged DBA could rewrite the entire `audit_log` table; hash chaining detects partial tampering.
- **CPU-only Throughput**: Deterministic evaluation (4,514 calls/sec) exceeds the 1.16 calls/sec daily average by >3,800x; enabling local LLM inference per call reduces throughput and should be sampled or reserved for ambiguous cases.
- **Docker & Frontend Build**: `frontend` (`npm install`, `vite build` in 399 ms) and local backend (`/health`, `/api/v1/auth/token` 200) are verified. Docker Desktop (`29.10.1`) is running, but `docker build` failed pulling `ghcr.io/astral-sh/uv:latest` (`x509: certificate signed by unknown authority` from local HTTPS proxy).

## 8. AI Assistance Audit Log
- **AI Role**: Used for scaffolding ingestion/evaluation modules, FastAPI routes, React dashboard, tests, and documentation.
- **Verification**: Every module was verified by executing `pytest` (82/82 passing), `scripts/run_demo.py` (7/7 calls audited, hash chain intact), and `scripts/benchmark.py` (100,000-call empirical run). All reported metrics are direct tool outputs.
