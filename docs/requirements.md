# VoiceGuard Requirements Document

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform
**Challenge**: Yubi Engineering Campus Challenge – Problem 4
**Version**: 1.0
**Date**: 2026-12-04

---

## 1. Functional Requirements

### 1.1 Call Ingestion & Recording
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-001 | System SHALL accept voice call recordings in standard audio formats (WAV, MP3, FLAC) | P0 |
| FR-002 | System SHALL support real-time streaming ingestion for live call auditing | P1 |
| FR-003 | System SHALL extract metadata (caller ID, timestamp, duration, agent ID, tenant ID) | P0 |
| FR-004 | System SHALL assign unique immutable call identifiers (UUID v7) | P0 |
| FR-005 | System SHALL support batch upload of historical calls for backfill | P1 |

### 1.2 Transcript Processing
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-010 | System SHALL transcribe audio to text using ASR (Whisper.cpp or compatible local model) | P0 |
| FR-011 | System SHALL perform speaker diarization (agent vs caller) | P0 |
| FR-012 | System SHALL segment transcripts into utterances with timestamps | P0 |
| FR-013 | System SHALL extract entities (PII, account numbers, amounts, dates) | P0 |
| FR-014 | System SHALL compute conversation-level features (sentiment, intent, topics) | P1 |

### 1.3 Deterministic Policy Evaluation
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-020 | System SHALL evaluate conversations against declarative policy rules | P0 |
| FR-021 | Policy rules SHALL be defined in YAML/JSON with version control | P0 |
| FR-022 | System SHALL support rule types: regex, keyword, entity, structural, temporal | P0 |
| FR-023 | System SHALL classify violations by severity: CRITICAL, HIGH, MEDIUM, LOW, INFO | P0 |
| FR-024 | System SHALL produce deterministic, reproducible evaluation results | P0 |
| FR-025 | System SHALL provide evidence traces for every violation (utterance IDs, timestamps) | P0 |
| FR-026 | Critical violations SHALL NEVER be downgraded by AI evaluation | P0 |
| FR-027 | Incomplete evaluations SHALL NEVER be marked SAFE | P0 |

### 1.4 AI Semantic Evaluation (Optional Enhancement)
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-030 | System MAY provide AI-powered semantic analysis for nuanced violations | P1 |
| FR-031 | AI evaluation SHALL only augment, never override deterministic findings | P0 |
| FR-032 | AI evaluation SHALL provide confidence scores and reasoning | P1 |
| FR-033 | AI evaluation SHALL be disabled by default, opt-in per tenant | P1 |

### 1.5 Invariant Verification
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-040 | System SHALL verify system invariants across all evaluations | P0 |
| FR-041 | Invariants SHALL include: no duplicate events, evidence traceability, tenant isolation | P0 |
| FR-042 | System SHALL generate invariant violation reports | P0 |
| FR-043 | Historical evaluations SHALL remain reproducible with same policy version | P0 |

### 1.6 Audit & Analytics
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-050 | System SHALL produce per-call audit reports (JSON, PDF, HTML) | P0 |
| FR-051 | System SHALL support tenant-level dashboards and aggregations | P0 |
| FR-052 | System SHALL provide compliance trend analysis over time | P1 |
| FR-053 | System SHALL export data for external SIEM/BI tools | P1 |
| FR-054 | System SHALL support custom report templates | P2 |

### 1.7 Multi-Tenant Isolation
| ID | Requirement | Priority |
|----|-------------|----------|
| FR-060 | System SHALL enforce strict tenant data isolation at all layers | P0 |
| FR-061 | System SHALL support tenant-specific policy rule sets | P0 |
| FR-062 | System SHALL support tenant-specific retention policies | P1 |
| FR-063 | Cross-tenant data access SHALL be impossible by design | P0 |

---

## 2. Non-Functional Requirements

### 2.1 Performance & Scale
| ID | Requirement | Target |
|----|-------------|--------|
| NFR-001 | Throughput | 100,000 calls/day (~1.16 calls/sec average, burst to 100/sec) |
| NFR-002 | End-to-end latency (ingest → audit report) | < 5 minutes for 95th percentile |
| NFR-003 | Transcription latency | < 2x real-time (e.g., 10 min call → < 20 min) |
| NFR-004 | Policy evaluation latency | < 500ms per call |
| NFR-005 | Concurrent tenant support | 1,000+ tenants |
| NFR-006 | Data retention | Configurable per tenant (default 7 years) |

### 2.2 Reliability & Availability
| ID | Requirement | Target |
|----|-------------|--------|
| NFR-010 | Uptime | 99.9% |
| NFR-011 | Data durability | 99.999999999% (11 9's) |
| NFR-012 | Recovery Time Objective (RTO) | < 1 hour |
| NFR-013 | Recovery Point Objective (RPO) | < 5 minutes |
| NFR-014 | Graceful degradation | Queue backpressure, no data loss |

### 2.3 Security & Compliance
| ID | Requirement | Target |
|----|-------------|--------|
| NFR-020 | Encryption at rest | AES-256 |
| NFR-021 | Encryption in transit | TLS 1.3 |
| NFR-022 | PII handling | Automatic detection, masking, access logging |
| NFR-023 | Audit logging | Immutable, tamper-evident logs for all operations |
| NFR-024 | Access control | RBAC with tenant-scoped roles |
| NFR-025 | Compliance | SOC 2 Type II ready, GDPR, CCPA considerations |

### 2.4 Operability
| ID | Requirement | Target |
|----|-------------|--------|
| NFR-030 | Observability | Structured logs, metrics, distributed tracing |
| NFR-031 | Deployability | Zero-downtime deployments, rollback < 5 min |
| NFR-032 | Testability | Contract tests, chaos engineering ready |
| NFR-033 | Debuggability | Replay any evaluation with same inputs |

---

## 3. System Boundaries & External Dependencies

### 3.1 External Interfaces
```
┌─────────────────────────────────────────────────────────────┐
│                      VoiceGuard Core                         │
├─────────────┬─────────────┬─────────────┬───────────────────┤
│  Ingestion  │ Processing  │  Evaluation │    Audit/Export   │
│   API       │  Pipeline   │   Engine    │     API           │
└──────┬──────┴──────┬──────┴──────┬──────┴─────────┬────────┘
       │             │             │                │
  ┌────▼────┐   ┌─────▼─────┐ ┌────▼─────┐    ┌─────▼─────┐
  │ Object  │   │  Message  │ │  Policy  │    │  Report   │
  │ Storage │   │   Queue   │ │  Store   │    │  Storage  │
  │ (S3/MinIO)│   │ (Redis/   │ │ (Git/DB) │    │ (S3/DB)   │
  │         │   │  RabbitMQ)│ │          │    │           │
  └─────────┘   └───────────┘ └──────────┘    └───────────┘
```

### 3.2 Required Infrastructure (Self-Hosted)
| Component | Technology Options | Notes |
|-----------|-------------------|-------|
| Object Storage | MinIO (local), S3-compatible | Audio files, exports |
| Message Queue | Redis Streams, RabbitMQ | Async processing |
| Policy Store | Git + SQLite/PostgreSQL | Version-controlled rules |
| Metadata DB | PostgreSQL | Call metadata, audit trails |
| Cache | Redis | Transcription cache, rate limiting |
| Compute | Kubernetes (K3s), Docker Compose | Worker scaling |

### 3.3 Optional AI/ML Dependencies
| Component | Technology | Notes |
|-----------|-----------|-------|
| ASR | Whisper.cpp (local), faster-whisper | CPU-optimized |
| Diarization | pyannote.audio (local) | Requires HF token for models |
| Embeddings | sentence-transformers (local) | Semantic search |
| LLM (optional) | Ollama, llama.cpp | Local inference only |

---

## 4. Assumptions & Constraints

### 4.1 Assumptions
| ID | Assumption | Validation |
|----|------------|------------|
| A-001 | Audio duration avg 5-10 minutes per call | Industry standard |
| A-002 | Peak load 10x average (100 calls/sec) | Call center patterns |
| A-003 | 80% of calls need full transcription + evaluation | Compliance requirement |
| A-004 | Tenants manage their own policy rules | Self-service model |
| A-005 | Local CPU (Intel Iris Xe) can handle Whisper.cpp base model | Benchmark needed |
| A-006 | No GPU available in deployment environment | Constraint |

### 4.2 Constraints
| ID | Constraint | Impact |
|----|------------|--------|
| C-001 | No paid cloud APIs | All ML must run locally |
| C-002 | No paid cloud services | Self-hosted infrastructure only |
| C-003 | Python 3.12 only | Language/runtime fixed |
| C-004 | Windows 11 development, Linux deployment | Cross-platform compatibility |
| C-005 | Intel Iris Xe (integrated graphics) | Limited compute for ML |
| C-006 | No Docker currently installed | Need installation for deployment |
| C-007 | Deterministic results required | No non-deterministic ML for critical paths |

### 4.3 Unresolved Questions
| ID | Question | Decision Needed |
|----|----------|-----------------|
| Q-001 | Exact ASR model size (tiny/base/small/medium) | Accuracy vs latency tradeoff |
| Q-002 | Diarization approach (pyannote vs simple VAD) | Speaker separation quality |
| Q-003 | Message queue: Redis Streams vs RabbitMQ | Operational complexity |
| Q-004 | Metadata DB: SQLite (embedded) vs PostgreSQL | Scale vs simplicity |
| Q-005 | Policy language: custom DSL vs Rego/OPA | Expressiveness vs adoption |
| Q-006 | Real-time streaming vs batch-only for MVP | Architecture complexity |

---

## 5. Invariant Register

| ID | Invariant | Category | Enforcement |
|----|-----------|----------|-------------|
| INV-001 | No duplicate committed events for same call_id | Data Integrity | Idempotency keys, DB unique constraint |
| INV-002 | Critical deterministic violations cannot be downgraded | Safety | Evaluation engine hard-rule |
| INV-003 | Incomplete evaluations never marked SAFE | Safety | State machine enforcement |
| INV-004 | Every violation references valid evidence (utterance ID + timestamp) | Traceability | Schema validation |
| INV-005 | Tenant data never accessible by other tenants | Isolation | Row-level security, API gateways |
| INV-006 | Completed evaluations have immutable audit records | Auditability | Append-only log, hash chaining |
| INV-007 | Historical evaluations reproducible with same policy version | Reproducibility | Policy versioning, input snapshots |
| INV-008 | Policy evaluation is pure function: (transcript, policy) → result | Determinism | No external state in evaluator |
| INV-009 | Audio files immutable once ingested | Data Integrity | Write-once storage, content-addressed |
| INV-010 | All PII detected and logged before processing | Privacy | Pipeline stage gate |

---

## 6. Acceptance Criteria for Phase 1

- [ ] Requirements document reviewed and approved
- [ ] Architecture decision records created for key choices
- [ ] Threat model documented
- [ ] System architecture diagrams completed
- [ ] Technology selections justified with ADRs
- [ ] Capacity model validated for 100K calls/day
- [ ] Risk register populated with mitigations

---

## 7. References

- Yubi Engineering Campus Challenge – Problem 4 specification
- OWASP Top 10 for LLM Applications
- NIST AI Risk Management Framework
- ISO 27001 Annex A controls for audit logging
- GDPR Article 32 (security of processing)