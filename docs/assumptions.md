# VoiceGuard Assumptions & Constraints Register

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform
**Version**: 1.0
**Date**: 2026-12-04
**Source**: Derived from requirements.md, system-architecture.md, threat-model.md

---

## 1. Technical Assumptions

| ID | Assumption | Rationale | Validation Method | Risk if Wrong |
|----|------------|-----------|-------------------|---------------|
| TA-001 | Average call duration 5-10 minutes | Industry standard for customer service calls | Analyze sample data from pilot tenants | Under/over provisioning compute |
| TA-002 | Peak load 10x average (100 calls/sec) | Call center traffic patterns (business hours) | Load test with realistic diurnal pattern | Queue backup, SLA breach |
| TA-003 | 80% of calls need full transcription + evaluation | Compliance requirements typically cover all calls | Confirm with pilot tenants | Over/under estimation of transcription capacity |
| TA-004 | Whisper.cpp base model runs on Intel Iris Xe | CPU-only constraint, no GPU available | Benchmark on target hardware before Phase 2 | Transcription too slow, need model quantization |
| TA-005 | pyannote.audio models accessible via HF token | Required for speaker diarization | Verify HF token access in CI/CD | Fallback to VAD-only (lower quality) |
| TA-006 | Python 3.12 available on deployment targets | Specified in constraints | Verify in Docker base image | Build failures |
| TA-007 | Redis Streams supports required throughput | 100K msgs/day = ~1.2 msg/sec avg, 100/sec peak | Redis benchmark on target hardware | Need RabbitMQ or Kafka |
| TA-008 | PostgreSQL handles metadata write load | ~100K inserts/day + reads | pgbench on target hardware | Need read replicas or partitioning |
| TA-009 | MinIO handles object throughput | 100K × 10MB = 1TB/day ingest | MinIO benchmark | Need distributed MinIO or S3 |
| TA-010 | Local LLM (Ollama/llama.cpp) runs on CPU | Optional AI augmentation, no GPU | Benchmark 7B model on Iris Xe | Disable AI augmentation if too slow |

---

## 2. Business Assumptions

| ID | Assumption | Rationale | Validation Method | Risk if Wrong |
|----|------------|-----------|-------------------|---------------|
| BA-001 | Tenants self-manage policy rules | Reduces operational burden, enables customization | Pilot tenant feedback | Need managed policy service |
| BA-002 | Tenants provide audio in standard formats | WAV/MP3/FLAC are universal | Document supported formats clearly | Need transcoding service |
| BA-003 | 7-year default retention meets compliance | Common regulatory requirement (SOX, PCI, GDPR) | Legal review per jurisdiction | Configurable per tenant |
| BA-004 | Per-call audit report sufficient for compliance | Most regulations require per-interaction evidence | Compliance audit of sample reports | Need additional report types |
| BA-005 | Real-time streaming not required for MVP | Batch processing covers 95% of use cases | Pilot tenant requirements | Add streaming in Phase 2 |
| BA-006 | Single-region deployment acceptable | Cost constraint, no paid cloud | Business continuity plan | Add multi-region in future |

---

## 3. Environmental Constraints

| ID | Constraint | Impact | Mitigation |
|----|------------|--------|------------|
| EC-001 | No paid cloud APIs (OpenAI, Anthropic, AWS, GCP, Azure) | All ML must run locally | Whisper.cpp, pyannote, Ollama, local embeddings |
| EC-002 | No paid cloud services (managed DB, queue, storage) | Self-hosted infrastructure only | MinIO, PostgreSQL, Redis, K3s on commodity hardware |
| EC-003 | Python 3.12 only | Language/runtime fixed | Pin python_version in pyproject.toml |
| EC-004 | Windows 11 development, Linux deployment | Cross-platform compatibility | Docker containers, CI on Linux runners |
| EC-005 | Intel Iris Xe (integrated graphics) only | Limited compute for ML | Model quantization, smaller models, CPU optimization |
| EC-006 | Docker not currently installed | Need installation for deployment | Install Docker + Docker Compose in setup |
| EC-007 | No Kubernetes cluster initially | K3s for local/dev, standard K8s for prod | K3s single-node for dev, HA for prod |
| EC-008 | Deterministic results required for safety | No non-deterministic ML on critical path | Pure Python evaluator, AI only advisory |

---

## 4. Unresolved Questions (Decision Log)

| ID | Question | Options | Decision Criteria | Status | Decision |
|----|----------|---------|-------------------|--------|----------|
| UQ-001 | ASR model size | tiny/base/small/medium | Accuracy vs latency on Iris Xe | **PENDING** | Benchmark in Phase 2 |
| UQ-002 | Diarization approach | pyannote.audio vs VAD-only | Speaker separation quality vs complexity | **PENDING** | Try pyannote first, fallback VAD |
| UQ-003 | Message queue | Redis Streams vs RabbitMQ | Operational complexity vs features | **PENDING** | Redis Streams (simpler, sufficient) |
| UQ-004 | Metadata DB | SQLite vs PostgreSQL | Scale vs operational simplicity | **PENDING** | PostgreSQL (multi-tenant, RLS) |
| UQ-005 | Policy language | Custom YAML DSL vs Rego/OPA | Expressiveness vs adoption curve | **PENDING** | Custom YAML + Rego for complex rules |
| UQ-006 | Real-time streaming | Batch-only MVP vs streaming | Architecture complexity vs latency | **PENDING** | Batch-only MVP, streaming Phase 2 |
| UQ-007 | Container runtime | gVisor vs runc vs Kata | Security vs performance | **PENDING** | gVisor (balance) |
| UQ-008 | TLS certificate management | cert-manager + Let's Encrypt vs self-signed | Automation vs trust | **PENDING** | cert-manager for prod, self-signed dev |
| UQ-009 | Observability stack | Prometheus+Grafana+Loki vs Datadog (paid) | Cost vs features | **PENDING** | Prometheus stack (free) |
| UQ-010 | Report generation | WeasyPrint (HTML→PDF) vs ReportLab | Ease of templating vs control | **PENDING** | WeasyPrint (HTML templates) |

---

## 5. Dependency Assumptions

| ID | Dependency | Version Constraint | Reason | Alternative |
|----|------------|-------------------|--------|-------------|
| DA-001 | Python | ==3.12.* | Constraint | None |
| DA-002 | FastAPI | >=0.109,<0.110 | Modern async, Pydantic v2 | Starlette |
| DA-003 | Pydantic | >=2.6,<3.0 | Validation, serialization | attrs + cattrs |
| DA-004 | SQLAlchemy | >=2.0,<3.0 | Async ORM | Tortoise ORM |
| DA-005 | asyncpg | >=0.28,<1.0 | PostgreSQL driver | psycopg3 |
| DA-006 | redis | >=5.0,<6.0 | Redis client | redis-py |
| DA-007 | minio | >=7.2,<8.0 | S3-compatible storage | boto3 + localstack |
| DA-008 | whisper.cpp | Latest stable | ASR engine | faster-whisper |
| DA-009 | pyannote.audio | Latest stable | Diarization | VAD (webrtcvad) |
| DA-010 | presido | Latest stable | PII detection | regex + spaCy |
| DA-011 | ollama | Latest stable | Local LLM | llama.cpp direct |
| DA-012 | pytest | >=8.0,<9.0 | Testing | unittest |
| DA-013 | pytest-asyncio | >=0.23,<1.0 | Async testing | anyio |
| DA-014 | ruff | >=0.3,<1.0 | Linting/formatting | black + isort + flake8 |
| DA-015 | mypy | >=1.8,<2.0 | Type checking | pyright |

---

## 6. Capacity Assumptions (Validated in Phase 5)

| ID | Assumption | Calculation | Validation |
|----|------------|-------------|------------|
| CA-001 | 100K calls/day = 1.16 calls/sec avg | 100,000 / 86,400 | Load test |
| CA-002 | Peak 10x = 11.6 calls/sec | Industry pattern | Load test with diurnal curve |
| CA-003 | 5 min avg call → 10 min transcription (2x realtime) | Whisper.cpp base model | Benchmark |
| CA-004 | 11.6 peak × 10 min = 116 concurrent transcriptions | Little's Law | Load test |
| CA-005 | 116 workers × 1.5GB = 174GB RAM for transcription | Whisper.cpp memory | Benchmark |
| CA-006 | +32 cores for workers = 148 cores total | Pipeline stages | Load test |
| CA-007 | 100K × 10MB = 1TB/day raw audio | 10MB avg WAV | Sample data |
| CA-008 | 2-day hot storage = 2TB NVMe | Buffer for processing | Operational |
| CA-009 | 7-year cold = ~2.5PB raw, ~500TB compressed | Retention policy | Capacity planning |
| CA-010 | PostgreSQL: 100K rows/day calls, 1M rows/day utterances | Metadata volume | pgbench |

---

## 7. Assumption Validation Plan

### Phase 1 (Architecture) - Static Validation
- [ ] Review assumptions with stakeholders
- [ ] Document decision rationale for each unresolved question
- [ ] Create ADRs for key technology choices

### Phase 2 (Transcription Pipeline) - Benchmark Validation
- [ ] **TA-004**: Benchmark Whisper.cpp tiny/base/small on Iris Xe
- [ ] **TA-005**: Test pyannote.audio diarization quality
- [ ] **DA-008/009**: Measure transcription + diarization latency
- [ ] **CA-003/004/005**: Validate capacity model with real measurements

### Phase 3 (Evaluation Engine) - Functional Validation
- [ ] **INV-001..010**: Test all invariants with property-based testing
- [ ] **TA-006**: Verify Python 3.12 compatibility
- [ ] **DA-002..007**: Integration test full stack

### Phase 4 (Reports & AI) - Integration Validation
- [ ] **TA-010**: Benchmark local LLM on CPU
- [ ] **UQ-006**: Validate batch-only latency meets NFR-002
- [ ] **UQ-005**: Test policy language expressiveness

### Phase 5 (Hardening & Scale) - Load Validation
- [ ] **CA-001..010**: Full 100K calls/day simulation
- [ ] **NFR-001..014**: Verify all non-functional requirements
- [ ] **EC-001..008**: Confirm no paid dependencies slipped in
- [ ] **Threat model**: Penetration test, chaos engineering

### Phase 6 (Delivery) - Final Validation
- [ ] All assumptions validated or explicitly deferred
- [ ] Unresolved questions resolved or documented as known limitations
- [ ] Capacity model matches measured performance

---

## 8. Known Limitations (Explicit Acceptances)

| ID | Limitation | Reason | Mitigation |
|----|------------|--------|------------|
| KL-001 | No GPU acceleration | Hardware constraint | CPU-optimized models, quantization |
| KL-002 | Single-region deployment | Cost constraint | Documented DR plan, backup strategy |
| KL-003 | Batch-only processing (MVP) | Architecture simplicity | Streaming in Phase 2 |
| KL-004 | pyannote.audio requires HF token | Model licensing | Pre-download models, VAD fallback |
| KL-005 | No managed services | Constraint | Self-hosted operational expertise needed |
| KL-006 | Local LLM limited to small models (7B) | CPU RAM limit | Advisory-only, disabled by default |
| KL-007 | English-only ASR initially | Whisper.cpp model availability | Multi-lingual models in future |
| KL-008 | No real-time collaboration features | Scope | Future enhancement |

---

*End of Assumptions & Constraints Register*