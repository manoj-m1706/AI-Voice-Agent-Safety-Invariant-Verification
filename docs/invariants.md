# VoiceGuard Invariant Register

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform
**Version**: 1.0
**Date**: 2026-12-04
**Source**: Derived from requirements.md, threat-model.md, and system-architecture.md

---

## 1. Core Safety Invariants (Non-Negotiable)

These invariants are **hard-coded** into the evaluation engine and **cannot be disabled, overridden, or configured away**. They represent the minimum safety floor.

### INV-001: No Duplicate Committed Events
| Property | Detail |
|----------|--------|
| **Statement** | For any given `call_id`, exactly one evaluation result shall be committed to the system. |
| **Category** | Data Integrity |
| **Severity if Violated** | CRITICAL |
| **Enforcement Point** | Ingestion API (idempotency key) + Metadata DB (unique constraint) |
| **Mechanism** | 1. Client provides UUIDv7 `idempotency_key` with each ingest request<br>2. Redis `SETNX idempotency:{key} {call_id}` with 24h TTL<br>3. PostgreSQL unique index on `calls.idempotency_key`<br>4. Duplicate returns existing `call_id` with status `DUPLICATE` |
| **Verification** | `SELECT COUNT(*) FROM calls WHERE idempotency_key = ?` must return 0 or 1 |
| **Test** | Submit same idempotency key 100x concurrently → exactly 1 call record created |

### INV-002: Critical Deterministic Violations Cannot Be Downgraded
| Property | Detail |
|----------|--------|
| **Statement** | Any violation classified as `CRITICAL` by the deterministic evaluator shall never be reclassified to a lower severity by any subsequent process (including AI augmentation). |
| **Category** | Safety |
| **Severity if Violated** | CRITICAL |
| **Enforcement Point** | Deterministic Evaluation Engine (hard-coded rule) |
| **Mechanism** | ```python<br>def apply_ai_augmentation(det_result: EvaluationResult, ai_result: AIResult) -> EvaluationResult:<br>    # CRITICAL violations are frozen<br>    critical_violations = [v for v in det_result.violations if v.severity == Severity.CRITICAL]<br>    # AI can only ADD violations, never modify existing CRITICAL ones<br>    for ai_violation in ai_result.violations:<br>        if not any(dv.evidence_overlaps(ai_violation) for dv in critical_violations):<br>            det_result.violations.append(ai_violation)<br>    return det_result<br>``` |
| **Verification** | Post-evaluation assertion: `all(v.severity == original_severity for v in original_critical)` |
| **Test** | Inject CRITICAL violation → run AI augmentation → verify severity unchanged |

### INV-003: Incomplete Evaluations Never Marked SAFE
| Property | Detail |
|----------|--------|
| **Statement** | An evaluation that did not complete all required stages (transcription, diarization, segmentation, entity extraction, PII detection, deterministic evaluation, invariant verification) shall never receive a final status of `SAFE`. |
| **Category** | Safety |
| **Severity if Violated** | CRITICAL |
| **Enforcement Point** | Evaluation Engine State Machine |
| **Mechanism** | ```python<br>class EvaluationStatus(Enum):<br>    PENDING = "pending"<br>    TRANSCRIBING = "transcribing"<br>    DIARIZING = "diarizing"<br>    SEGMENTING = "segmenting"<br>    EXTRACTING = "extracting"<br>    DETECTING_PII = "detecting_pii"<br>    EVALUATING = "evaluating"<br>    VERIFYING_INVARIANTS = "verifying_invariants"<br>    AI_AUGMENTING = "ai_augmenting"<br>    COMPLETED = "completed"<br>    INCOMPLETE = "incomplete"<br>    ERROR = "error"<br><br># Only COMPLETED with zero critical violations → SAFE<br>def compute_final_status(state: EvaluationStatus, violations: List[Violation]) -> FinalStatus:<br>    if state != EvaluationStatus.COMPLETED:<br>        return FinalStatus.INCOMPLETE  # NEVER SAFE<br>    if any(v.severity == Severity.CRITICAL for v in violations):<br>        return FinalStatus.VIOLATION<br>    return FinalStatus.SAFE<br>``` |
| **Verification** | State machine: `COMPLETED` is only reachable via `VERIFYING_INVARIANTS → COMPLETED` transition |
| **Test** | Kill worker at each stage → verify final status is INCOMPLETE or ERROR, never SAFE |

### INV-004: Every Violation References Valid Evidence
| Property | Detail |
|----------|--------|
| **Statement** | Every `Violation` object must contain at least one `Evidence` entry with valid `utterance_id` that exists in the transcript, valid timestamp range within the call duration, and matched text that actually appears in the referenced utterance. |
| **Category** | Traceability |
| **Severity if Violated** | HIGH |
| **Enforcement Point** | Violation schema validation (Pydantic) + Evaluation Engine |
| **Mechanism** | ```python<br>class Evidence(BaseModel):<br>    utterance_id: UUID<br>    start_ms: int = Field(ge=0)<br>    end_ms: int = Field(gt=0)<br>    speaker: Speaker<br>    matched_text: str = Field(min_length=1)<br>    <br>    @model_validator(mode='after')<br>    def verify_against_transcript(self) -> 'Evidence':<br>        utterance = transcript.get_utterance(self.utterance_id)<br>        if not utterance:<br>            raise ValueError(f"Utterance {self.utterance_id} not found")<br>        if not (utterance.start_ms <= self.start_ms < self.end_ms <= utterance.end_ms):<br>            raise ValueError("Evidence timestamps outside utterance bounds")<br>        if self.matched_text not in utterance.text:<br>            raise ValueError("Matched text not found in utterance")<br>        return self<br>``` |
| **Verification** | Schema validation on every Violation creation |
| **Test** | Create violation with fake utterance_id → validation error |

### INV-005: Tenant Data Never Accessible by Other Tenants
| Property | Detail |
|----------|--------|
| **Statement** | No code path shall allow a tenant to read, write, or infer the existence of another tenant's call recordings, transcripts, evaluations, policies, or metadata. |
| **Category** | Isolation |
| **Severity if Violated** | CRITICAL |
| **Enforcement Point** | Multi-layer: API Gateway → Application → Database → Storage → Cache → Queue |
| **Mechanism** | ```python<br># 1. API Gateway: JWT must contain tenant_id, validated against token signature<br># 2. Application: Every query scoped by tenant_id from JWT<br># 3. Database: Row-Level Security policy<br>CREATE POLICY tenant_isolation ON calls<br>    USING (tenant_id = current_setting('app.current_tenant_id'));<br># 4. Storage: MinIO bucket policy with prefix condition<br>{"Condition": {"StringEquals": {"s3:prefix": "tenant-${aws:userid}/*"}}}<br># 5. Cache: Redis ACL user per tenant, key prefix "tenant:{id}:"<br># 6. Queue: Redis Streams consumer group per tenant, stream key "queue:tenant:{id}"<br>``` |
| **Verification** | 1. Integration test: Tenant A API key cannot GET Tenant B call<br>2. SQL test: `SET app.current_tenant_id = 'B'; SELECT * FROM calls;` returns 0 rows for Tenant A data<br>3. MinIO test: Presigned URL for tenant A prefix cannot access tenant B object |
| **Test** | Cross-tenant access attempt matrix (API, DB, Storage, Cache, Queue) → all 403/404 |

### INV-006: Completed Evaluations Have Immutable Audit Records
| Property | Detail |
|----------|--------|
| **Statement** | Every evaluation that reaches `COMPLETED` status must have a corresponding entry in the append-only audit log with hash chaining, and this record must be immutable (cannot be updated or deleted). |
| **Category** | Auditability |
| **Severity if Violated** | HIGH |
| **Enforcement Point** | Persistence Layer (Audit Log Table + Trigger) |
| **Mechanism** | ```sql<br>CREATE TABLE audit_log (<br>    id BIGSERIAL PRIMARY KEY,<br>    evaluation_id UUID NOT NULL,<br>    call_id UUID NOT NULL,<br>    tenant_id UUID NOT NULL,<br>    policy_version VARCHAR(64) NOT NULL,<br>    status VARCHAR(32) NOT NULL,<br>    violations_json JSONB NOT NULL,<br>    invariants_passed BOOLEAN NOT NULL,<br>    prev_hash BYTEA NOT NULL,  -- SHA256 of previous row<br>    row_hash BYTEA NOT NULL,    -- SHA256 of this row (includes prev_hash)<br>    created_at TIMESTAMPTZ DEFAULT NOW()<br>);<br><br>-- Trigger prevents UPDATE/DELETE<br>CREATE TRIGGER audit_log_immutable<br>    BEFORE UPDATE OR DELETE ON audit_log<br>    FOR EACH ROW EXECUTE FUNCTION reject_modification();<br>``` |
| **Verification** | 1. `UPDATE audit_log SET ...` → rejected<br>2. Hash chain verification: `verify_audit_chain()` returns true<br>3. External log shipping to WORM storage (CloudTrail, Loki with retention) |
| **Test** | Attempt UPDATE/DELETE on audit_log → error. Verify chain integrity after 10K entries. |

### INV-007: Historical Evaluations Reproducible With Same Policy Version
| Property | Detail |
|----------|--------|
| **Statement** | Re-running the deterministic evaluator with the exact same transcript, policy version, and configuration must produce bitwise-identical evaluation results (same violations, same evidence, same status). |
| **Category** | Reproducibility |
| **Severity if Violated** | HIGH |
| **Enforcement Point** | Evaluation Engine (Pure Function) + Policy Versioning |
| **Mechanism** | ```python<br># Evaluator is a pure function: (Transcript, PolicyVersion, Config) -> EvaluationResult<br># No I/O, no randomness, no external calls, no time-dependent logic<br># Policy versions are immutable Git tags: v1.0.0, v1.0.1, etc.<br># Input snapshot stored at evaluation time:<br>class EvaluationInputSnapshot(BaseModel):<br>    transcript_hash: str  # SHA256 of transcript JSON<br>    policy_version: str   # Git tag<br>    policy_hash: str      # SHA256 of compiled policy<br>    config_hash: str      # SHA256 of evaluator config<br>    evaluator_version: str  # Git commit of evaluator code<br><br>def verify_reproducibility(call_id: UUID) -> bool:<br>    original = get_evaluation_result(call_id)<br>    snapshot = get_input_snapshot(call_id)<br>    transcript = load_transcript(call_id)<br>    policy = load_policy_version(snapshot.policy_version)<br>    rerun = deterministic_evaluate(transcript, policy, snapshot.config)<br>    return rerun == original  # Deep equality<br>``` |
| **Verification** | Nightly job: sample 1000 evaluations → verify reproducibility |
| **Test** | Golden test suite: 50 fixed transcripts × 10 policy versions → assert bitwise equality |

### INV-008: Policy Evaluation Is Pure Function
| Property | Detail |
|----------|--------|
| **Statement** | The deterministic evaluation function shall have no side effects: no database writes, no network calls, no file I/O, no mutable global state, no randomness, no time-dependent logic. |
| **Category** | Determinism |
| **Severity if Violated** | CRITICAL |
| **Enforcement Point** | Code Review + Static Analysis + Architecture |
| **Mechanism** | ```python<br># Enforced by architecture: evaluator is a standalone module<br># No imports of: database, redis, http, filesystem, time, random<br># Type signature proves purity:<br>def evaluate(\n>    transcript: Transcript,\n>    policy: CompiledPolicy,\n>    config: EvaluatorConfig\n>) -> EvaluationResult:\n>    ...  # No I/O possible\n><br># Static analysis check in CI:<br># - bandit: no subprocess, no socket, no requests<br># - custom AST check: no attribute access on forbidden modules<br>``` |
| **Verification** | 1. CI: `bandit -r evaluator/` passes<br>2. CI: Custom purity check passes<br>3. Architecture: Evaluator in separate package with no external deps |
| **Test** | Run evaluator in sandbox with no network/fs access → succeeds |

### INV-009: Audio Files Immutable Once Ingested
| Property | Detail |
|----------|--------|
| **Statement** | Once an audio file is successfully ingested and stored, it cannot be modified, overwritten, or deleted through any API. Only the retention lifecycle policy may delete it after the configured retention period. |
| **Category** | Data Integrity |
| **Severity if Violated** | HIGH |
| **Enforcement Point** | Object Storage (MinIO) + Ingestion API |
| **Mechanism** | 1. MinIO: Bucket versioning enabled + Object Lock (WORM) with governance mode<br>2. Object key format: `tenant/{tenant_id}/calls/{call_id}/{sha256}.wav` (content-addressed)<br>3. API: No PUT/DELETE endpoints for audio objects<br>4. Retention: Separate lifecycle job deletes only after `retention_days` |
| **Verification** | 1. MinIO: `mc version` shows versioning enabled<br>2. MinIO: `mc retention get` shows governance mode<br>3. API: No endpoint matches `DELETE /audio/*` or `PUT /audio/*` |
| **Test** | Attempt to overwrite audio via MinIO SDK → rejected. Attempt via API → 404. |

### INV-010: All PII Detected and Logged Before Processing
| Property | Detail |
|----------|--------|
| **Statement** | Before any transcript data is processed by enrichment, evaluation, or AI augmentation stages, PII detection must complete and all detected PII entities must be logged to the audit trail with their location and type. |
| **Category** | Privacy |
| **Severity if Violated** | HIGH |
| **Enforcement Point** | Pipeline Stage Gate (PII Detection → Enrichment) |
| **Mechanism** | ```python<br>class PipelineStage(Enum):<br>    TRANSCRIBE = 1<br>    DIARIZE = 2<br>    SEGMENT = 3<br>    EXTRACT_ENTITIES = 4<br>    DETECT_PII = 5  # GATE: must complete before stage 6\n>    COMPUTE_FEATURES = 6<br>    EVALUATE = 7<br>    VERIFY_INVARIANTS = 8<br>    AI_AUGMENT = 9<br><br>async def run_pipeline(call_id: UUID):<br>    # ... stages 1-4 ...\n>    pii_entities = await detect_pii(transcript)\n>    # MANDATORY: Log before proceeding\n>    await audit_log.log_pii_detection(call_id, pii_entities)\n>    # Only then proceed\n>    features = await compute_features(transcript, pii_entities)\n>    # ...\n>``` |
| **Verification** | 1. Pipeline code review: `detect_pii` called before `compute_features`/`evaluate`<br>2. Audit log query: Every call has PII detection entry before feature/eval entries |
| **Test** | Pipeline with PII detection disabled → fails at stage gate. Verify audit log entry exists. |

---

## 2. Operational Invariants

### INV-011: Queue Message Processed Exactly Once
| Property | Detail |
|----------|--------|
| **Statement** | Every message enqueued to the processing queue shall be processed exactly once (not zero, not multiple). |
| **Category** | Reliability |
| **Enforcement** | Redis Streams consumer groups + manual ACK + idempotent processing |
| **Verification** | Message counter: `enqueued == processed + failed + pending` |

### INV-012: Worker Heartbeat Within Threshold
| Property | Detail |
|----------|--------|
| **Statement** | Every active worker shall emit a heartbeat at least every 30 seconds. Missing heartbeat for 90 seconds marks worker as unhealthy. |
| **Category** | Observability |
| **Enforcement** | Redis `worker:heartbeat:{worker_id}` with TTL 90s + monitoring alert |

### INV-013: Policy Version Monotonic
| Property | Detail |
|----------|--------|
| **Statement** | Policy versions for a given tenant must follow semantic versioning and never decrease. |
| **Category** | Integrity |
| **Enforcement** | Git tag validation: `v{major}.{minor}.{patch}` with `major.minor.patch` lexicographically increasing |

### INV-014: Evaluation Latency Bound
| Property | Detail |
|----------|--------|
| **Statement** | Deterministic evaluation (excluding transcription) must complete within 500ms for 99th percentile. |
| **Category** | Performance |
| **Enforcement** | Histogram metric `evaluation_duration_ms` with alert on p99 > 500ms |

### INV-015: Audit Log Hash Chain Unbroken
| Property | Detail |
|----------|--------|
| **Statement** | The audit log hash chain must be verifiable from genesis to latest entry at all times. |
| **Category** | Auditability |
| **Enforcement** | Background verification job every 5 minutes + alert on break |

---

## 3. Invariant Violation Response Matrix

| Invariant | Detection | Automatic Response | Manual Response |
|-----------|-----------|-------------------|-----------------|
| INV-001 | DB unique constraint violation | Reject request, return existing call_id | N/A (prevented) |
| INV-002 | Post-eval assertion failure | Crash evaluator, alert, DLQ message | Investigate AI augmentation code |
| INV-003 | State machine invalid transition | Mark INCOMPLETE, alert | Review worker crash logs |
| INV-004 | Pydantic validation error | Reject violation, mark evaluation ERROR | Fix rule pattern causing bad evidence |
| INV-005 | Cross-tenant query returns data | Block request, alert security team | Incident response playbook |
| INV-006 | Audit log trigger rejection | Reject UPDATE/DELETE, alert | Investigate tampering attempt |
| INV-007 | Reproducibility check fails | Alert, quarantine policy version | Re-evaluate affected calls |
| INV-008 | Static analysis failure | CI fails, block merge | Fix impurity in evaluator |
| INV-009 | MinIO Object Lock rejection | Reject overwrite, alert | Investigate malicious attempt |
| INV-010 | Pipeline stage gate timeout | Mark INCOMPLETE, alert | Fix PII detection performance |

---

## 4. Verification Checklist (Pre-Release)

### Static Verification (CI)
- [ ] Purity check on evaluator module passes
- [ ] Bandit security scan passes
- [ ] Schema validation tests pass
- [ ] RLS policy tests pass (100% coverage on tenant isolation queries)
- [ ] Hash chain verification logic tested

### Dynamic Verification (Integration Tests)
- [ ] Idempotency test: 1000 concurrent duplicate requests → 1 record
- [ ] Cross-tenant matrix: 10 tenants × 5 operations × 3 layers = 150 tests all 403
- [ ] Reproducibility: 50 golden transcripts × 10 policies = 500 bitwise checks
- [ ] PII gate: Pipeline with detection disabled → fails at gate
- [ ] Critical violation downgrade attempt → assertion failure
- [ ] Incomplete evaluation → never SAFE

### Operational Verification (Staging)
- [ ] Load test: 100K calls/day simulated → all invariants hold
- [ ] Chaos test: Kill workers mid-pipeline → no duplicates, no SAFE incomplete
- [ ] Failure injection: DB partition, Redis OOM, MinIO unavailable → graceful degradation
- [ ] Audit log verification: 1M entries → hash chain intact

---

## 5. Invariant Evolution Policy

| Change Type | Process |
|-------------|---------|
| Add new invariant | ADR + design review + implementation + tests + documentation |
| Modify invariant enforcement | ADR + backward compatibility analysis + staged rollout |
| Remove invariant | **FORBIDDEN** - invariants can only be added or strengthened |
| Relax invariant severity | **FORBIDDEN** - severity can only increase |

---

*End of Invariant Register*