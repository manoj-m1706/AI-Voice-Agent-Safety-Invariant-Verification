# VoiceGuard System Architecture

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform
**Version**: 1.0
**Date**: 2026-12-04
**Status**: Draft for Review

---

## 1. High-Level Architecture

```mermaid
%%{init: {'theme': 'base', 'themeVariables': {'primaryColor': '#1e3a5f', 'secondaryColor': '#2d5a87', 'tertiaryColor': '#3a7bc8'}}}%%
graph TB
    subgraph EXT[External Systems]
        CLIENT[Voice Agent Platforms\nTwilio, Vonage, Custom SIP]
        SIEM[SIEM/BI Tools\nSplunk, Elastic, Grafana]
        ADMIN[Admin Console\nTenant Management]
    end

    subgraph INGEST[Ingestion Layer]
        API[Ingestion API\nFastAPI + Pydantic]
        VALIDATOR[Schema Validator\nAudio + Metadata]
        IDEMPOTENT[Idempotency Layer\nRedis + UUIDv7]
    end

    subgraph STORAGE[Storage Layer]
        OBJ[Object Storage\nMinIO/S3\nAudio + Exports]
        META[Metadata DB\nPostgreSQL\nCalls, Tenants, Policies]
        CACHE[Cache Layer\nRedis\nTranscripts, Rate Limits]
        POLICY[Policy Store\nGit + SQLite\nVersioned Rules]
    end

    subgraph QUEUE[Message Queue]
        MQ[Redis Streams\nPartitioned by Tenant]
        DLQ[Dead Letter Queue\nFailed Processing]
    end

    subgraph PROCESS[Processing Pipeline]
        WORKER_POOL[Worker Pool\nHorizontal Scaling]
        
        subgraph TRANSCRIBE[Transcription Stage]
            ASR[ASR Engine\nWhisper.cpp\nCPU Optimized]
            DIARIZE[Diarization\npyannote.audio/VAD]
            SEGMENT[Segmentation\nUtterance Boundaries]
        end

        subgraph ENRICH[Enrichment Stage]
            ENTITY[Entity Extraction\nRegex + NER]
            PII[PII Detection\nPresidio/Regex]
            FEATURE[Feature Computation\nSentiment, Intent]
        end
    end

    subgraph EVAL[Evaluation Engine]
        DET_EVAL[Deterministic Evaluator\nPure Function\n(Transcript, Policy) → Result]
        AI_EVAL[AI Semantic Evaluator\nOptional, Augmentation Only]
        INVARIANT[Invariant Verifier\nSystem Invariants Check]
    end

    subgraph AUDIT[Audit & Export]
        REPORT[Report Generator\nJSON/PDF/HTML]
        DASHBOARD[Dashboard API\nAggregations, Trends]
        EXPORT[Export Service\nSIEM, BI, Custom]
    end

    %% Connections
    CLIENT -->|HTTPS/TLS| API
    ADMIN -->|HTTPS/TLS| API
    API --> VALIDATOR
    VALIDATOR --> IDEMPOTENT
    IDEMPOTENT --> OBJ
    IDEMPOTENT --> META
    IDEMPOTENT --> MQ
    
    MQ --> WORKER_POOL
    WORKER_POOL --> ASR
    ASR --> DIARIZE
    DIARIZE --> SEGMENT
    SEGMENT --> ENTITY
    ENTITY --> PII
    PII --> FEATURE
    FEATURE --> DET_EVAL
    
    POLICY --> DET_EVAL
    DET_EVAL --> INVARIANT
    INVARIANT -->|Augment| AI_EVAL
    AI_EVAL -.->|Optional| DET_EVAL
    
    DET_EVAL --> META
    DET_EVAL --> OBJ
    DET_EVAL --> REPORT
    REPORT --> DASHBOARD
    REPORT --> EXPORT
    EXPORT --> SIEM
    
    DLQ -.->|Retry/Alert| WORKER_POOL

    classDef external fill:#f5f5f5,stroke:#999,stroke-dasharray: 5 5;
    classDef ingest fill:#e3f2fd,stroke:#1976d2;
    classDef storage fill:#fff3e0,stroke:#f57c00;
    classDef queue fill:#e8eaf6,stroke:#3f51b5;
    classDef process fill:#e8f5e9,stroke:#388e3c;
    classDef eval fill:#fce4ec,stroke:#c2185b;
    classDef audit fill:#f3e5f5,stroke:#7b1fa2;

    class CLIENT,SIEM,ADMIN external;
    class API,VALIDATOR,IDEMPOTENT ingest;
    class OBJ,META,CACHE,POLICY storage;
    class MQ,DLQ queue;
    class WORKER_POOL,ASR,DIARIZE,SEGMENT,ENTITY,PII,FEATURE process;
    class DET_EVAL,AI_EVAL,INVARIANT eval;
    class REPORT,DASHBOARD,EXPORT audit;
```

---

## 2. Component Architecture

### 2.1 Ingestion API (FastAPI)
```mermaid
classDiagram
    class IngestionAPI {
        +POST /calls/ingest
        +POST /calls/batch
        +GET /calls/{call_id}/status
        +GET /calls/{call_id}/report
        +GET /tenants/{tenant_id}/calls
    }
    
    class CallIngestRequest {
        +tenant_id: UUID
        +agent_id: UUID
        +caller_id: String
        +audio_format: Enum[WAV, MP3, FLAC]
        +audio_data: Bytes/Base64URL
        +metadata: CallMetadata
        +idempotency_key: UUIDv7
    }
    
    class CallMetadata {
        +started_at: DateTime
        +duration_seconds: Int
        +direction: Enum[INBOUND, OUTBOUND]
        +tags: Dict[String, String]
    }
    
    IngestionAPI --> CallIngestRequest
    IngestionAPI --> CallMetadata
```

### 2.2 Processing Pipeline (Async Workers)
```mermaid
graph LR
    subgraph PIPELINE[Processing Pipeline per Call]
        A[Fetch Audio\nfrom Object Store] --> B[Transcribe\nWhisper.cpp]
        B --> C[Diarize\npyannote/VAD]
        C --> D[Segment\nUtterances]
        D --> E[Extract Entities\nRegex + NER]
        E --> F[Detect PII\nPresidio]
        F --> G[Compute Features\nSentiment/Intent]
        G --> H[Deterministic\nEvaluation]
        H --> I[Invariant\nVerification]
        I --> J[Optional AI\nAugmentation]
        J --> K[Persist Results\n+ Generate Report]
    end
    
    K --> L[(Metadata DB)]
    K --> M[(Object Store)]
    K --> N[Message Queue\nACK/NACK]
```

### 2.3 Deterministic Evaluation Engine
```mermaid
classDiagram
    class PolicyRule {
        +id: String
        +name: String
        +severity: Enum[CRITICAL, HIGH, MEDIUM, LOW, INFO]
        +type: Enum[REGEX, KEYWORD, ENTITY, STRUCTURAL, TEMPORAL]
        +pattern: String
        +conditions: List[Condition]
        +enabled: Boolean
    }
    
    class Condition {
        +field: String
        +operator: Enum[EQ, NE, CONTAINS, MATCHES, GT, LT, IN, NOT_IN]
        +value: Any
    }
    
    class EvaluationContext {
        +transcript: Transcript
        +policy_version: String
        +tenant_id: UUID
        +call_id: UUID
    }
    
    class Violation {
        +rule_id: String
        +severity: Severity
        +evidence: List[Evidence]
        +message: String
        +timestamp: DateTime
    }
    
    class Evidence {
        +utterance_id: UUID
        +start_ms: Int
        +end_ms: Int
        +speaker: Enum[AGENT, CALLER]
        +matched_text: String
    }
    
    class EvaluationResult {
        +call_id: UUID
        +policy_version: String
        +status: Enum[SAFE, VIOLATION, INCOMPLETE, ERROR]
        +violations: List[Violation]
        +invariants_passed: Boolean
        +ai_augmentation: Optional[AIResult]
        +evaluated_at: DateTime
        +duration_ms: Int
    }
    
    PolicyRule --> Condition
    EvaluationContext --> Transcript
    DeterministicEvaluator --> PolicyRule
    DeterministicEvaluator --> EvaluationContext
    DeterministicEvaluator --> EvaluationResult
    EvaluationResult --> Violation
    Violation --> Evidence
```

---

## 3. Call Ingestion Lifecycle

```mermaid
sequenceDiagram
    participant Client as Voice Platform
    participant API as Ingestion API
    participant Idempotent as Idempotency Layer
    participant ObjStore as Object Storage
    participant MetaDB as Metadata DB
    participant Queue as Message Queue
    participant Worker as Processing Worker

    Client->>API: POST /calls/ingest {audio, metadata, idempotency_key}
    API->>API: Validate schema (Pydantic)
    API->>Idempotent: Check idempotency_key
    alt Duplicate Key
        Idempotent-->>API: Existing call_id
        API-->>Client: 200 OK {call_id, status: DUPLICATE}
    else New Key
        Idempotent->>Idempotent: Reserve key (Redis SETNX)
        API->>ObjStore: PUT audio/{call_id}.wav
        API->>MetaDB: INSERT call record (PENDING)
        API->>Queue: PUSH {call_id, tenant_id, priority}
        API-->>Client: 202 Accepted {call_id, status: QUEUED}
        
        Queue->>Worker: Deliver message
        Worker->>ObjStore: GET audio/{call_id}.wav
        Worker->>Worker: Process pipeline (transcribe→evaluate)
        Worker->>MetaDB: UPDATE call record (COMPLETED + results)
        Worker->>ObjStore: PUT report/{call_id}.json
        Worker->>Queue: ACK
    end
```

---

## 4. Transcript Processing Lifecycle

```mermaid
stateDiagram-v2
    [*] --> AUDIO_RECEIVED
    AUDIO_RECEIVED --> TRANSCRIBING: Worker picks up
    TRANSCRIBING --> DIARIZING: ASR complete
    DIARIZING --> SEGMENTING: Speakers identified
    SEGMENTING --> ENTITY_EXTRACTION: Utterances bounded
    ENTITY_EXTRACTION --> PII_DETECTION: Entities found
    PII_DETECTION --> FEATURE_COMPUTATION: PII masked/logged
    FEATURE_COMPUTATION --> DETERMINISTIC_EVAL: Features ready
    DETERMINISTIC_EVAL --> INVARIANT_CHECK: Evaluation complete
    INVARIANT_CHECK --> AI_AUGMENTATION: Invariants pass
    AI_AUGMENTATION --> REPORT_GENERATION: Optional AI done
    INVARIANT_CHECK --> REPORT_GENERATION: AI disabled
    REPORT_GENERATION --> PERSISTED: Report generated
    PERSISTED --> [*]
    
    TRANSCRIBING --> FAILED: ASR error
    DIARIZING --> FAILED: Diarization error
    SEGMENTING --> FAILED: Segmentation error
    ENTITY_EXTRACTION --> FAILED: NER error
    PII_DETECTION --> FAILED: PII error
    FEATURE_COMPUTATION --> FAILED: Feature error
    DETERMINISTIC_EVAL --> FAILED: Evaluation error
    INVARIANT_CHECK --> FAILED: Invariant violation
    AI_AUGMENTATION --> FAILED: AI error (non-blocking)
    REPORT_GENERATION --> FAILED: Report error
    
    FAILED --> DLQ: Max retries exceeded
    DLQ --> [*]: Alert + Manual review
```

---

## 5. Deterministic Policy Evaluation

```mermaid
flowchart TD
    A[Transcript + Policy Version] --> B{Policy Cache\nHit?}
    B -->|Yes| C[Load Cached Rules]
    B -->|No| D[Load from Policy Store\nGit + SQLite]
    D --> E[Compile Rules\nRegex/Entity/Structural]
    E --> F[Cache Compiled Rules]
    C --> G[Evaluate Rules\nAgainst Transcript]
    F --> G
    G --> H{Any Rule\nMatched?}
    H -->|No| I[Result: SAFE\nNo Violations]
    H -->|Yes| J[Collect Violations\nwith Evidence]
    J --> K{Any CRITICAL\nViolation?}
    K -->|Yes| L[Status: VIOLATION\nCritical Found]
    K -->|No| M{Any HIGH/MEDIUM\nViolation?}
    M -->|Yes| N[Status: VIOLATION\nNon-Critical Found]
    M -->|No| O[Status: SAFE\nInfo Only]
    L --> P[Invariant Verification]
    N --> P
    O --> P
    I --> P
    P --> Q{All Invariants\nPass?}
    Q -->|Yes| R[Final Result\n+ AI Augmentation Opt-in]
    Q -->|No| S[Status: INCOMPLETE\nInvariant Failure]
    S --> T[Alert + DLQ]
    R --> U[Persist + Report]
```

---

## 6. AI Semantic Evaluation (Optional)

```mermaid
flowchart TD
    A[Deterministic Result] --> B{AI Evaluation\nEnabled for Tenant?}
    B -->|No| C[Return Deterministic Result]
    B -->|Yes| D[Prepare Context\nTranscript + Violations]
    D --> E[Call Local LLM\nOllama/llama.cpp]
    E --> F[Semantic Analysis\nNuanced Patterns]
    F --> G{Confidence\n> Threshold?}
    G -->|Yes| H[Augment Result\n+ AI Findings]
    G -->|No| I[Log Low Confidence\nNo Augmentation]
    H --> J[Merge: Deterministic\n+ AI (Non-Overriding)]
    I --> J
    J --> C
    
    style A fill:#fce4ec
    style C fill:#e8f5e9
    style J fill:#fff3e0
```

**Critical Rule**: AI findings are ADVISORY only. They:
- Add context/suggestions
- Never change violation severity
- Never remove deterministic violations
- Flagged with `source: "ai"` in audit trail

---

## 7. Invariant Verification Architecture

```mermaid
classDiagram
    class InvariantVerifier {
        +verify(result: EvaluationResult, context: InvariantContext): InvariantResult
        +check_no_duplicates(call_id): Boolean
        +check_critical_not_downgraded(violations): Boolean
        +check_incomplete_not_safe(status, violations): Boolean
        +check_evidence_traceability(violations): Boolean
        +check_tenant_isolation(call_id, tenant_id): Boolean
        +check_audit_record_exists(evaluation_id): Boolean
        +check_reproducibility(policy_version, inputs): Boolean
        +check_evaluation_purity(evaluator): Boolean
        +check_audio_immutability(call_id): Boolean
        +check_pii_logged_before_processing(call_id): Boolean
    }
    
    class InvariantContext {
        +call_id: UUID
        +tenant_id: UUID
        +policy_version: String
        +audio_hash: String
        +processing_log: List[ProcessingStep]
    }
    
    class InvariantResult {
        +all_passed: Boolean
        +failures: List[InvariantFailure]
        +checked_at: DateTime
    }
    
    class InvariantFailure {
        +invariant_id: String
        +description: String
        +severity: Enum[CRITICAL, HIGH]
        +details: Dict
    }
    
    InvariantVerifier --> InvariantContext
    InvariantVerifier --> InvariantResult
    InvariantResult --> InvariantFailure
```

### Invariant Enforcement Points

| Invariant | Enforcement Layer | Mechanism |
|-----------|-------------------|-----------|
| INV-001 (No Duplicates) | Ingestion API | Redis SETNX + DB Unique Constraint |
| INV-002 (Critical Not Downgraded) | Evaluation Engine | Hard-coded rule in evaluator |
| INV-003 (Incomplete ≠ SAFE) | Evaluation Engine | State machine: PENDING → COMPLETE/INCOMPLETE |
| INV-004 (Evidence Traceability) | Evaluation Engine | Schema validation on Violation creation |
| INV-005 (Tenant Isolation) | API Gateway + DB | Row-Level Security (RLS) + Middleware |
| INV-006 (Audit Records) | Persistence Layer | Append-only table + Hash chaining |
| INV-007 (Reproducibility) | Policy Store | Git versioning + Input snapshots |
| INV-008 (Pure Evaluation) | Evaluation Engine | No I/O, no external calls in evaluator |
| INV-009 (Audio Immutability) | Object Storage | Write-once, content-addressed (SHA256) |
| INV-010 (PII Logged) | Pipeline Gate | Mandatory stage before enrichment |

---

## 8. Audit & Analytics Subsystem

```mermaid
graph TB
    subgraph REPORTS[Report Generation]
        PER_CALL[Per-Call Report\nJSON + PDF + HTML]
        TENANT_DASH[Tenant Dashboard\nAggregations + Trends]
        COMPLIANCE[Compliance Reports\nRegulatory Formats]
        CUSTOM[Custom Templates\nJinja2/Handlebars]
    end
    
    subgraph EXPORTS[Export Pipeline]
        SIEM_EXPORT[SIEM Export\nCEF/JSON/CSV]
        BI_EXPORT[BI Export\nParquet/Arrow]
        API_EXPORT[API Export\nREST + GraphQL]
        STREAM_EXPORT[Stream Export\nKafka/Redis Streams]
    end
    
    subgraph QUERY[Query Layer]
        OLAP[OLAP Engine\nClickHouse/DuckDB]
        SEARCH[Full-Text Search\nElasticsearch/Meilisearch]
        AGG[Aggregation API\nPre-computed + Ad-hoc]
    end
    
    EVAL_RESULT[Evaluation Results] --> PER_CALL
    EVAL_RESULT --> TENANT_DASH
    EVAL_RESULT --> COMPLIANCE
    EVAL_RESULT --> CUSTOM
    
    PER_CALL --> SIEM_EXPORT
    PER_CALL --> BI_EXPORT
    TENANT_DASH --> API_EXPORT
    AGG --> STREAM_EXPORT
    
    OLAP --> AGG
    SEARCH --> API_EXPORT
```

---

## 9. Asynchronous Processing Architecture

```mermaid
graph LR
    subgraph PRODUCERS[Producers]
        INGEST_API[Ingestion API]
        RETRY[Retry Scheduler]
        ADMIN[Admin Actions]
    end
    
    subgraph QUEUES[Redis Streams - Partitioned by Tenant]
        HIGH_PRI[High Priority\nReal-time Calls]
        NORMAL_PRI[Normal Priority\nBatch Calls]
        LOW_PRI[Low Priority\nBackfill/Reprocess]
        DLQ[Dead Letter Queue]
    end
    
    subgraph CONSUMERS[Worker Pools - Auto-scaling]
        REALTIME_W[Realtime Workers\nGPU/CPU Optimized]
        BATCH_W[Batch Workers\nCPU Optimized]
        RETRY_W[Retry Workers\nExponential Backoff]
    end
    
    INGEST_API -->|Priority Routing| HIGH_PRI
    INGEST_API -->|Priority Routing| NORMAL_PRI
    RETRY --> LOW_PRI
    ADMIN --> HIGH_PRI
    
    HIGH_PRI --> REALTIME_W
    NORMAL_PRI --> BATCH_W
    LOW_PRI --> RETRY_W
    REALTIME_W -.->|Failed| DLQ
    BATCH_W -.->|Failed| DLQ
    RETRY_W -.->|Max Retries| DLQ
    
    DLQ -->|Alert| PAGER[PagerDuty/AlertManager]
    DLQ -->|Manual Review| ADMIN_UI[Admin UI]
```

### Worker Scaling Model for 100K Calls/Day

| Metric | Calculation | Configuration |
|--------|-------------|---------------|
| Avg calls/sec | 100,000 / 86,400 | ~1.16/sec |
| Peak calls/sec | 10x average | ~11.6/sec |
| Transcription time | 2x real-time (5 min call) | ~10 min CPU time |
| Concurrent workers needed | Peak × Transcription time | ~120 workers |
| Worker pool (K8s HPA) | Min 20, Max 200 | CPU-based scaling |
| Queue partitions | By tenant_id hash | 32 partitions |

---

## 10. Failure Handling & Recovery

```mermaid
stateDiagram-v2
    [*] --> HEALTHY
    HEALTHY --> DEGRADED: Component Failure
    DEGRADED --> HEALTHY: Recovery
    DEGRADED --> CRITICAL: Cascading Failure
    CRITICAL --> DEGRADED: Partial Recovery
    CRITICAL --> DOWN: Total Failure
    DOWN --> HEALTHY: Full Restore
    
    state HEALTHY {
        [*] --> ALL_GREEN
        ALL_GREEN --> ALL_GREEN
    }
    
    state DEGRADED {
        [*] --> QUEUE_BACKLOG
        QUEUE_BACKLOG --> SLOW_TRANSCRIPTION
        SLOW_TRANSCRIPTION --> PARTIAL_API
        PARTIAL_API --> QUEUE_BACKLOG
    }
    
    state CRITICAL {
        [*] --> DB_UNAVAILABLE
        DB_UNAVAILABLE --> QUEUE_FULL
        QUEUE_FULL --> WORKERS_DOWN
        WORKERS_DOWN --> DB_UNAVAILABLE
    }
```

### Recovery Strategies

| Failure Mode | Detection | Recovery Action | RTO |
|--------------|-----------|-----------------|-----|
| Worker crash | Heartbeat missing | K8s restart + queue re-deliver | < 30s |
| Transcription OOM | Process exit code | Retry with smaller model | < 2min |
| DB connection pool exhausted | Pool metrics | Scale DB / connection retry | < 1min |
| Redis queue full | Memory pressure | Backpressure + scale consumers | < 1min |
| Object storage unavailable | Health check | Failover to replica | < 5min |
| Policy store corrupt | Git fsck | Restore from Git remote | < 5min |
| Region outage | Multi-region health | Failover to DR region | < 1hr |

---

## 11. Multi-Tenant Isolation

```mermaid
graph TB
    subgraph TENANT_A[Tenant A]
        API_A[API Gateway\nJWT: tenant=A]
        WORKERS_A[Workers\nNamespace: tenant-a]
        DB_A[DB Schema\nRLS: tenant_id=A]
        STORAGE_A[Object Storage\nPrefix: tenant-a/]
        POLICY_A[Policy Store\nBranch: tenant-a]
    end
    
    subgraph TENANT_B[Tenant B]
        API_B[API Gateway\nJWT: tenant=B]
        WORKERS_B[Workers\nNamespace: tenant-b]
        DB_B[DB Schema\nRLS: tenant_id=B]
        STORAGE_B[Object Storage\nPrefix: tenant-b/]
        POLICY_B[Policy Store\nBranch: tenant-b]
    end
    
    subgraph SHARED[Shared Infrastructure]
        INGRESS[Ingress Controller\nTLS Termination]
        K8S[Kubernetes Cluster\nNamespaces + NetworkPolicies]
        REDIS[Redis Cluster\nACL per Tenant]
        MONITORING[Monitoring\nTenant-scoped Metrics]
    end
    
    INGRESS --> API_A
    INGRESS --> API_B
    API_A --> WORKERS_A
    API_B --> WORKERS_B
    WORKERS_A --> DB_A
    WORKERS_B --> DB_B
    WORKERS_A --> STORAGE_A
    WORKERS_B --> STORAGE_B
    WORKERS_A --> POLICY_A
    WORKERS_B --> POLICY_B
    WORKERS_A --> REDIS
    WORKERS_B --> REDIS
    WORKERS_A --> MONITORING
    WORKERS_B --> MONITORING
    K8S --> WORKERS_A
    K8S --> WORKERS_B
    
    style TENANT_A fill:#e3f2fd
    style TENANT_B fill:#e8f5e9
    style SHARED fill:#fff3e0
```

### Isolation Guarantees

| Layer | Mechanism | Verification |
|-------|-----------|--------------|
| Network | K8s NetworkPolicies | No cross-namespace traffic |
| Compute | K8s Namespaces + ResourceQuotas | CPU/Memory isolation |
| Data (DB) | PostgreSQL Row-Level Security | `tenant_id = current_setting('app.tenant_id')` |
| Data (Objects) | MinIO Bucket Policies | Prefix-based access control |
| Cache | Redis ACLs | Per-tenant user + key prefixes |
| Queue | Redis Streams + Consumer Groups | Partitioned by tenant_id |
| Policy | Git Branches + Signed Commits | Per-tenant policy branches |

---

## 12. Threat Model Summary

```mermaid
graph TD
    subgraph ATTACKERS[Threat Actors]
        EXTERNAL[External Attacker]
        MALICIOUS_TENANT[Malicious Tenant]
        INSIDER[Malicious Insider]
        COMPROMISED_WORKER[Compromised Worker]
    end
    
    subgraph ASSETS[Assets]
        CALL_DATA[Call Recordings + Transcripts]
        PII_DATA[PII + Sensitive Entities]
        POLICY_RULES[Policy Rules + Config]
        AUDIT_LOGS[Audit Trails + Reports]
        TENANT_CREDS[Tenant API Keys]
        INFRA_CREDS[Infrastructure Secrets]
    end
    
    subgraph CONTROLS[Security Controls]
        TLS[TLS 1.3 Everywhere]
        AUTH[JWT + mTLS]
        RBAC[RBAC + RLS]
        ENCRYPT[AES-256 + Key Rotation]
        AUDIT[Immutable Audit Logs]
        RATE_LIMIT[Rate Limiting + WAF]
        ISOLATION[Tenant Isolation]
        SIGNED[Signed Artifacts]
    end
    
    EXTERNAL -->|Network| TLS
    EXTERNAL -->|API| AUTH
    EXTERNAL -->|Data| ENCRYPT
    MALICIOUS_TENANT -->|Cross-tenant| ISOLATION
    MALICIOUS_TENANT -->|Privilege Escalation| RBAC
    INSIDER -->|Data Access| AUDIT
    INSIDER -->|Config Tampering| SIGNED
    COMPROMISED_WORKER -->|Lateral Movement| NETWORK_POLICIES
    COMPROMISED_WORKER -->|Data Exfiltration| ENCRYPT + DLP
    
    style ATTACKERS fill:#ffebee
    style ASSETS fill:#fff3e0
    style CONTROLS fill:#e8f5e9
```

---

## 13. Capacity Model: 100,000 Calls/Day Feasibility

### 13.1 Resource Requirements

| Component | Specification | Justification |
|-----------|--------------|---------------|
| **CPU (Transcription)** | 120 cores (Whisper.cpp base) | 100 peak calls × 10 min × 2x realtime / 60 = ~33 concurrent, ×3 safety = 100, + headroom |
| **CPU (Workers)** | 32 cores | Policy eval, enrichment, I/O |
| **Memory** | 256 GB RAM | Whisper.cpp ~1.5GB/model, 120 workers × 1.5GB = 180GB + OS + DB |
| **GPU (Optional)** | 1× A10G / RTX 4090 | 10x faster transcription if available |
| **Storage (Hot)** | 2 TB NVMe | 100K calls × 10MB avg = 1TB/day, 2-day buffer |
| **Storage (Cold)** | 50 TB HDD/S3 | 7-year retention = ~25PB raw, compressed ~5PB |
| **Network** | 10 Gbps | Peak ingress: 100 calls × 10MB / 60s = ~160 Mbps |
| **Redis** | 64 GB RAM | Queue + cache + rate limiting |
| **PostgreSQL** | 32 cores, 128 GB | Metadata + audit logs, partitioned by tenant/date |

### 13.2 Cost Estimate (Self-Hosted, Commodity Hardware)

| Item | Qty | Unit Cost | Total |
|------|-----|-----------|-------|
| Server (2× EPYC 7543, 256GB RAM, 2TB NVMe) | 3 | $8,000 | $24,000 |
| GPU Server (1× RTX 4090, 128GB RAM) | 1 | $6,000 | $6,000 |
| Storage Server (4× 18TB HDD) | 2 | $4,000 | $8,000 |
| Network (10GbE Switch, NICs) | 1 | $3,000 | $3,000 |
| **Total CapEx** | | | **~$41,000** |
| Power/Cooling (est. 3kW) | Monthly | $300 | $3,600/yr |
| **OpEx (Year 1)** | | | **~$45,000** |

### 13.3 Cloud Alternative (Comparison)

| Service | Monthly Cost (100K calls/day) |
|---------|------------------------------|
| AWS Transcribe | ~$2,400/mo (100K × 10min × $0.0004/min) |
| EC2 (c6i.8xlarge × 10) | ~$12,000/mo |
| RDS PostgreSQL (db.r6g.4xlarge) | ~$1,500/mo |
| ElastiCache (cache.r6g.2xlarge) | ~$800/mo |
| S3 Storage (10TB) | ~$230/mo |
| **Total Cloud/Month** | **~$17,000/mo** |

**Verdict**: Self-hosted breaks even at ~2.5 months. Given "no paid cloud services" constraint, self-hosted is mandatory.

---

## 14. Technology Decisions (ADR References)

| Decision | ADR | Status |
|----------|-----|--------|
| Language: Python 3.12 | ADR-0001 | Accepted |
| API Framework: FastAPI | ADR-0002 | Accepted |
| ASR: Whisper.cpp (local) | ADR-0003 | Proposed |
| Diarization: pyannote.audio | ADR-0004 | Proposed |
| Message Queue: Redis Streams | ADR-0005 | Proposed |
| Metadata DB: PostgreSQL | ADR-0006 | Proposed |
| Object Storage: MinIO | ADR-0007 | Proposed |
| Policy Language: Custom YAML + Rego | ADR-0008 | Proposed |
| Container Orchestration: K3s | ADR-0009 | Proposed |
| Evaluation Engine: Pure Python | ADR-0010 | Accepted |

---

## 15. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| Whisper.cpp too slow on CPU | High | High | Benchmark early; fallback to faster-whisper; model quantization |
| pyannote.audio HF token required | Medium | Medium | Use VAD-only fallback; cache models locally |
| 100K calls/day exceeds single-node | Medium | High | Design for horizontal scaling from day 1; K3s + HPA |
| PII detection misses edge cases | Medium | High | Layered approach: regex + Presidio + manual review queue |
| Policy evaluation not deterministic | Low | Critical | Pure functions, no I/O, property-based testing |
| Tenant isolation bypass | Low | Critical | Defense in depth: NetworkPolicy + RLS + ACL + Code review |
| Audit log tampering | Low | High | Hash chaining + WORM storage + external log shipping |
| Schema evolution breaks reprocessing | Medium | Medium | Avro/Protobuf schemas + schema registry + versioned inputs |

---

## 16. Implementation Phases

### Phase 1: Foundation (Weeks 1-2)
- [ ] Project scaffolding (poetry, pytest, ruff, mypy)
- [ ] Core domain models (Call, Transcript, Policy, Evaluation)
- [ ] Ingestion API with idempotency
- [ ] MinIO + PostgreSQL + Redis setup (Docker Compose)
- [ ] Basic worker framework with Redis Streams

### Phase 2: Transcription Pipeline (Weeks 3-4)
- [ ] Whisper.cpp integration (Python bindings)
- [ ] Diarization (pyannote.audio or VAD fallback)
- [ ] Segmentation + utterance model
- [ ] Entity extraction + PII detection
- [ ] End-to-end pipeline test with sample audio

### Phase 3: Evaluation Engine (Weeks 5-6)
- [ ] Policy rule schema + parser
- [ ] Deterministic evaluator (pure functions)
- [ ] Rule types: regex, keyword, entity, structural, temporal
- [ ] Invariant verifier implementation
- [ ] Evidence traceability + violation model

### Phase 4: AI Augmentation & Reports (Weeks 7-8)
- [ ] Local LLM integration (Ollama/llama.cpp)
- [ ] AI semantic evaluator (advisory only)
- [ ] Report generator (JSON, HTML, PDF via WeasyPrint)
- [ ] Dashboard API + aggregations
- [ ] Export pipeline (SIEM, BI formats)

### Phase 5: Hardening & Scale (Weeks 9-10)
- [ ] Multi-tenant isolation (RLS, NetworkPolicies, ACLs)
- [ ] K3s deployment manifests + HPA
- [ ] Observability (OpenTelemetry, Prometheus, Grafana)
- [ ] Chaos engineering (Litmus/Gremlin)
- [ ] Load test: 100K calls/day simulation
- [ ] Security audit (42Crunch, bandit, safety)

### Phase 6: Documentation & Delivery (Week 11)
- [ ] API documentation (OpenAPI/Swagger)
- [ ] Architecture decision records
- [ ] Runbooks + operational guides
- [ ] Threat model + security assessment
- [ ] Final demo + handoff

---

## 17. Appendix: API Contracts

### Ingestion API
```yaml
openapi: 3.0.3
info:
  title: VoiceGuard Ingestion API
  version: 1.0.0
paths:
  /calls/ingest:
    post:
      summary: Ingest a single call recording
      requestBody:
        required: true
        content:
          multipart/form-data:
            schema:
              type: object
              required: [tenant_id, agent_id, audio_file, idempotency_key]
              properties:
                tenant_id: {type: string, format: uuid}
                agent_id: {type: string, format: uuid}
                caller_id: {type: string}
                audio_file: {type: string, format: binary}
                idempotency_key: {type: string, format: uuid}
                metadata:
                  type: object
                  properties:
                    started_at: {type: string, format: date-time}
                    duration_seconds: {type: integer}
                    direction: {type: string, enum: [INBOUND, OUTBOUND]}
      responses:
        '202':
          description: Accepted for processing
          content:
            application/json:
              schema:
                type: object
                properties:
                  call_id: {type: string, format: uuid}
                  status: {type: string, enum: [QUEUED]}
        '409':
          description: Duplicate idempotency key
          content:
            application/json:
              schema:
                type: object
                properties:
                  call_id: {type: string, format: uuid}
                  status: {type: string, enum: [DUPLICATE]}
```

---

*End of System Architecture Document*