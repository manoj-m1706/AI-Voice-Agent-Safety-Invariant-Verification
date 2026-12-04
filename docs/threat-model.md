# VoiceGuard Threat Model

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform
**Version**: 1.0
**Date**: 2026-12-04
**Methodology**: STRIDE + MITRE ATT&CK Mapping
**Status**: Draft for Review

---

## 1. System Overview

VoiceGuard is a multi-tenant platform for auditing AI voice agent conversations. It ingests call recordings, transcribes them, evaluates against safety policies, and produces compliance reports.

### 1.1 Trust Boundaries

```mermaid
graph TB
    subgraph INTERNET[Internet / Untrusted]
        CLIENT[Voice Platforms]
        ATTACKER[External Attacker]
    end
    
    subgraph DMZ[DMZ / Semi-Trusted]
        INGRESS[Ingress Controller\nTLS Termination\nWAF]
        API_GW[API Gateway\nAuthZ + Rate Limit]
    end
    
    subgraph APP[Application Layer / Trusted]
        INGEST_API[Ingestion API]
        WORKERS[Processing Workers]
        EVAL_ENGINE[Evaluation Engine]
        REPORT_API[Report API]
    end
    
    subgraph DATA[Data Layer / Highly Trusted]
        POSTGRES[(PostgreSQL\nRLS Enforced)]
        MINIO[(MinIO\nBucket Policies)]
        REDIS[(Redis\nACL Per Tenant)]
        POLICY_STORE[(Git + SQLite\nSigned Commits)]
    end
    
    subgraph INFRA[Infrastructure / Trusted]
        K8S[Kubernetes Control Plane]
        MONITORING[Observability Stack]
        SECRETS[Sealed Secrets / Vault]
    end
    
    CLIENT --> INGRESS
    ATTACKER -.-> INGRESS
    INGRESS --> API_GW
    API_GW --> INGEST_API
    API_GW --> REPORT_API
    INGEST_API --> POSTGRES
    INGEST_API --> MINIO
    INGEST_API --> REDIS
    WORKERS --> POSTGRES
    WORKERS --> MINIO
    WORKERS --> REDIS
    WORKERS --> POLICY_STORE
    EVAL_ENGINE --> POLICY_STORE
    REPORT_API --> POSTGRES
    REPORT_API --> MINIO
    K8S --> INGEST_API
    K8S --> WORKERS
    MONITORING --> ALL
    SECRETS --> ALL
```

---

## 2. Asset Inventory

| Asset ID | Asset | Classification | Description |
|----------|-------|----------------|-------------|
| AST-001 | Call Recordings | CONFIDENTIAL | Raw audio files (WAV/MP3/FLAC) |
| AST-002 | Transcripts | CONFIDENTIAL | Full conversation text with timestamps |
| AST-003 | PII Entities | HIGHLY CONFIDENTIAL | Extracted PII: SSN, CC, DOB, names, addresses |
| AST-004 | Policy Rules | INTERNAL | Tenant-specific safety policies |
| AST-005 | Evaluation Results | CONFIDENTIAL | Violations, evidence, scores |
| AST-006 | Audit Logs | HIGHLY CONFIDENTIAL | Immutable tamper-evident logs |
| AST-007 | Tenant API Keys | SECRET | Authentication credentials |
| AST-008 | Infrastructure Secrets | SECRET | DB passwords, TLS keys, signing keys |
| AST-009 | Model Weights | INTERNAL | Whisper.cpp, pyannote models |
| AST-010 | Report Artifacts | CONFIDENTIAL | Generated PDF/HTML/JSON reports |

---

## 3. STRIDE Analysis

### 3.1 Spoofing Identity

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-S-001 | Attacker uses stolen tenant API key to ingest calls | Tenant data contamination, quota exhaustion | Medium | Short-lived JWTs (15m), mTLS for platform-to-platform, key rotation, rate limiting per key | Low |
| T-S-002 | Attacker spoofs webhook callback to fake completion | False audit results, missed violations | Low | HMAC-signed callbacks, idempotency keys, source IP allowlist | Low |
| T-S-003 | Malicious tenant impersonates another tenant | Cross-tenant data access | Low | JWT contains tenant_id claim, validated at API gateway + RLS enforcement | Very Low |
| T-S-004 | Compromised worker presents fake evaluation results | Integrity violation | Low | Worker identity via SPIFFE, results signed, verification at ingestion | Very Low |

### 3.2 Tampering

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-T-001 | Attacker modifies audio file in object storage | Invalid transcription, missed violations | Medium | MinIO versioning + SHA256 verification at ingestion, immutable writes | Low |
| T-T-002 | Attacker modifies transcript in transit | False evaluation results | Low | TLS 1.3 everywhere, mTLS between services | Very Low |
| T-T-003 | Attacker modifies policy rules in Git | Policy bypass, false negatives | Medium | Signed commits required, branch protection, policy hash verified at eval time | Low |
| T-T-004 | Attacker modifies evaluation results in DB | Compliance fraud | Low | PostgreSQL RLS + audit trigger + hash chaining on audit log | Very Low |
| T-T-005 | Attacker modifies report after generation | False compliance evidence | Low | Reports content-addressed (SHA256), stored immutable, verification endpoint | Very Low |
| T-T-006 | Malicious tenant injects malicious regex (ReDoS) | DoS on evaluation engine | Medium | Regex timeout (100ms), complexity analysis, allowlist of safe patterns | Low |

### 3.3 Repudiation

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-R-001 | Tenant denies call was processed | Audit gap, compliance failure | Low | Immutable audit log with hash chaining, external log shipping to WORM storage | Very Low |
| T-R-002 | Admin denies policy change | Accountability gap | Low | Git commit signing, audit log on policy store, admin actions logged | Very Low |
| T-R-003 | Worker denies processing result | Integrity dispute | Low | Worker signs results, receipt stored in audit log | Very Low |

### 3.4 Information Disclosure

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-I-001 | Cross-tenant data leak via shared DB | PII exposure, regulatory fines | Medium | PostgreSQL RLS enforced at every query, tenant_id in JWT validated | Low |
| T-I-002 | Cross-tenant data leak via shared Redis | Session hijacking, cache poisoning | Medium | Redis ACL per tenant, key prefix isolation, separate databases | Low |
| T-I-003 | Cross-tenant data leak via shared MinIO | Audio/transcript exposure | Medium | Bucket policies per tenant prefix, IAM conditions | Low |
| T-I-004 | PII in logs/debug output | Accidental exposure | Medium | Structured logging with PII scrubbing, log level control, no PII in debug | Low |
| T-I-005 | Model extraction via API | IP theft, model inversion | Low | Rate limiting, no raw model access, only evaluation results | Very Low |
| T-I-006 | Infrastructure secrets in code/config | Full system compromise | Low | Sealed Secrets, Vault, no secrets in Git, .gitignore enforcement | Very Low |

### 3.5 Denial of Service

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-D-001 | Flood ingestion API with large audio files | Resource exhaustion, queue backup | High | Max file size (100MB), rate limiting per tenant, streaming upload to MinIO | Medium |
| T-D-002 | Malicious regex causes ReDoS in evaluation | Worker CPU exhaustion | Medium | Regex timeout (100ms), static analysis, worker CPU limits | Low |
| T-D-003 | Tenant uploads 100K calls in burst | Queue saturation, latency spike | Medium | Per-tenant rate limits, priority queues, auto-scaling workers | Medium |
| T-D-004 | Redis memory exhaustion | Queue unavailable, processing halt | Medium | Maxmemory policy, eviction alerts, separate Redis for cache vs queue | Low |
| T-D-005 | PostgreSQL connection exhaustion | API unavailable | Medium | Connection pooling (PgBouncer), max connections per tenant | Low |
| T-D-006 | MinIO disk full | Ingestion failure | Low | Disk monitoring, retention policies, tiered storage | Low |

### 3.6 Elevation of Privilege

| Threat ID | Scenario | Impact | Likelihood | Mitigation | Residual Risk |
|-----------|----------|--------|------------|------------|---------------|
| T-E-001 | Tenant exploits worker to escape container | Host compromise, cross-tenant access | Low | gVisor/Kata Containers, drop capabilities, read-only rootfs | Very Low |
| T-E-002 | SQL injection via policy rule parameters | DB admin access | Low | Parameterized queries, RLS, least-privilege DB users | Very Low |
| T-E-003 | Path traversal in object storage keys | Access other tenant files | Low | Path sanitization, prefix enforcement, MinIO policies | Very Low |
| T-E-004 | Malicious YAML deserialization | RCE on worker | Low | Safe YAML loader (no !!python/object), schema validation | Very Low |

---

## 4. MITRE ATT&CK Mapping

| Technique | Tactic | VoiceGuard Context | Detection | Mitigation |
|-----------|--------|-------------------|-----------|------------|
| T1190 Exploit Public-Facing Application | Initial Access | Ingestion API vulnerabilities | WAF alerts, anomalous request patterns | Secure coding, dependency scanning, pen testing |
| T1078 Valid Accounts | Initial Access | Stolen tenant API keys | Impossible travel, unusual API usage | Short JWT, MFA for admin, key rotation |
| T1059 Command and Scripting Interpreter | Execution | Malicious policy regex/YAML | Worker CPU spikes, timeout alerts | Sandboxing, timeouts, safe loaders |
| T1005 Data from Local System | Collection | Exfiltrate call recordings | Large egress from workers, MinIO access logs | Network policies, egress filtering, DLP |
| T1567 Exfiltration Over Web Service | Exfiltration | API-based data theft | Unusual API call volumes, large responses | Rate limiting, response size limits, audit logging |
| T1485 Data Destruction | Impact | Delete call recordings/audit logs | MinIO versioning alerts, DB delete triggers | Immutable writes, WORM storage, backup verification |
| T1491 Defacement | Impact | Modify compliance reports | Report hash mismatch alerts | Content-addressed storage, verification endpoint |

---

## 5. Attack Trees

### 5.1 Goal: Access Another Tenant's Call Recordings

```mermaid
graph TD
    ROOT[Access Tenant B's Recordings] --> A[Compromise Tenant A's API Key]
    ROOT --> B[Exploit Cross-Tenant Bug]
    ROOT --> C[Compromise Infrastructure]
    
    A --> A1[Phishing Tenant A Admin]
    A --> A2[Key in Public Repo]
    A --> A3[Weak Key Rotation]
    
    B --> B1[RLS Bypass via SQL Injection]
    B --> B2[Redis Key Collision]
    B --> B3[MinIO Policy Misconfig]
    B --> B4[Worker Namespace Escape]
    
    C --> C1[K8s Control Plane Compromise]
    C --> C2[Secrets Vault Compromise]
    C --> C3[Supply Chain Attack]
    
    style ROOT fill:#ffcdd2
    style A fill:#fff3e0
    style B fill:#fff3e0
    style C fill:#fff3e0
```

### 5.2 Goal: Bypass Safety Policy Evaluation

```mermaid
graph TD
    ROOT[Bypass Safety Evaluation] --> A[Modify Policy Rules]
    ROOT --> B[Tamper with Transcript]
    ROOT --> C[Downgrade Critical Violation]
    ROOT --> D[Skip Evaluation Entirely]
    
    A --> A1[Git Push Without Review]
    A --> A2[Compromise Policy Repo]
    A --> A3[Replay Old Policy Version]
    
    B --> B1[Modify Audio Pre-Ingest]
    B --> B2[Modify Transcript In-Queue]
    B --> B3[MITM Worker→DB]
    
    C --> C1[AI Override Bug]
    C --> C2[Invariant Check Bypass]
    C --> C3[State Machine Bug]
    
    D --> D1[Queue Message Drop]
    D --> D2[Worker Crash Before Eval]
    D --> D3[Status Marked SAFE Incorrectly]
    
    style ROOT fill:#ffcdd2
    style A fill:#fff3e0
    style B fill:#fff3e0
    style C fill:#fff3e0
    style D fill:#fff3e0
```

---

## 6. Security Controls Matrix

| Control | Layer | Implementation | Verification |
|---------|-------|---------------|--------------|
| TLS 1.3 | Transport | All service-to-service + external | Automated cert check in CI |
| mTLS | Transport | SPIFFE/SPIRE for service identity | Cert rotation test |
| JWT + RBAC | Application | Short-lived (15m), tenant-scoped | Token validation tests |
| PostgreSQL RLS | Data | `tenant_id = current_setting('app.tenant_id')` | RLS regression tests |
| Redis ACL | Data | Per-tenant user, key prefixes | Integration tests |
| MinIO Policies | Data | Bucket policy per tenant prefix | Policy simulation tests |
| Network Policies | Network | K8s NetworkPolicy deny-all + allowlist | Cilium policy audit |
| Container Hardening | Compute | gVisor, drop ALL caps, ro rootfs | Trivy scan in CI |
| Secrets Management | Infra | Sealed Secrets + Vault, no plaintext | Git secrets scan |
| Audit Logging | Observability | Structured, hash-chained, WORM | Log integrity verification |
| Rate Limiting | Application | Per-tenant, per-endpoint, adaptive | Load test validation |
| Input Validation | Application | Pydantic schemas, size limits | Fuzzing in CI |
| Safe Deserialization | Application | No pickle, safe YAML, JSON only | Bandit/safety scan |
| Regex Timeout | Application | 100ms hard timeout via signal | Chaos test |
| Immutable Storage | Data | MinIO versioning + WORM, Git signed | Compliance audit |
| Hash Chaining | Audit | Each log entry references prev hash | Verification script |

---

## 7. Data Flow Diagrams (DFD)

### 7.1 Level 0: Context Diagram

```mermaid
graph LR
    EXT_SYS[Voice Platforms] -->|HTTPS: Call Audio + Metadata| PROCESS[VoiceGuard System]
    ADMIN[Administrators] -->|HTTPS: Config + Reports| PROCESS
    AUDITORS[Auditors/SIEM] -->|HTTPS: Audit Data| PROCESS
    PROCESS -->|Storage| DB[(PostgreSQL)]
    PROCESS -->|Storage| OBJ[(MinIO)]
    PROCESS -->|Queue| MQ[(Redis Streams)]
    PROCESS -->|Policy| GIT[(Git Repo)]
```

### 7.2 Level 1: Ingestion Flow

```mermaid
graph TD
    CLIENT[Voice Platform] -->|1. POST /calls/ingest| API[Ingestion API]
    API -->|2. Validate Schema| VALIDATOR[Schema Validator]
    VALIDATOR -->|3. Check Idempotency| IDEMPOTENT[Redis SETNX]
    IDEMPOTENT -->|4a. Store Audio| MINIO[(MinIO)]
    IDEMPOTENT -->|4b. Create Record| POSTGRES[(PostgreSQL)]
    IDEMPOTENT -->|4c. Queue Job| REDIS[(Redis Streams)]
    API -->|5. 202 Accepted| CLIENT
    
    WORKER[Worker] -->|6. Consume Job| REDIS
    WORKER -->|7. Fetch Audio| MINIO
    WORKER -->|8. Process| PIPELINE[Pipeline]
    PIPELINE -->|9. Store Results| POSTGRES
    PIPELINE -->|10. Store Report| MINIO
    WORKER -->|11. ACK| REDIS
```

---

## 8. Privacy Impact Assessment

| Data Type | Legal Basis | Retention | Processing Purpose | Safeguards |
|-----------|-------------|-----------|-------------------|------------|
| Call Audio | Legitimate Interest / Contract | 7 years (configurable) | Safety auditing | Encryption at rest, access logging, minimization |
| Transcripts | Legitimate Interest / Contract | 7 years | Policy evaluation | PII masking in logs, RLS |
| PII Entities | Legitimate Interest | 7 years | Compliance detection | Auto-detection, separate PII table, encryption |
| Caller ID | Legitimate Interest | 7 years | Call correlation | Pseudonymization option |
| Agent ID | Contract | 7 years | Performance tracking | Role-based access |
| Metadata | Legitimate Interest | 7 years | Analytics, billing | Aggregation, anonymization |
| Audit Logs | Legal Obligation | 10 years | Compliance proof | Immutable, WORM, hash-chained |

---

## 9. Compliance Mapping

| Requirement | Standard | VoiceGuard Control | Evidence |
|-------------|----------|-------------------|----------|
| Access Control | SOC 2 CC6.1 | RBAC + RLS + mTLS | Policy docs, config audit |
| Encryption at Rest | SOC 2 CC6.7 / GDPR Art.32 | AES-256 (MinIO, PG, Redis) | Key management docs |
| Encryption in Transit | SOC 2 CC6.7 / GDPR Art.32 | TLS 1.3 everywhere | Cert transparency logs |
| Audit Logging | SOC 2 CC7.2 / ISO 27001 A.12.4 | Immutable hash-chained logs | Log samples, verification |
| Data Minimization | GDPR Art.5 | PII detection + masking | DPIA document |
| Right to Erasure | GDPR Art.17 | Tenant delete API + cascade | Deletion test report |
| Data Portability | GDPR Art.20 | Export API (JSON/Parquet) | Export test report |
| Incident Response | SOC 2 CC7.3 / ISO 27001 A.16 | Runbooks, alerting, PagerDuty | IR plan, tabletop exercise |

---

## 10. Residual Risk Register

| Risk ID | Description | Inherent Risk | Control Effectiveness | Residual Risk | Acceptance |
|---------|-------------|---------------|----------------------|---------------|------------|
| RR-001 | Zero-day in Whisper.cpp | High | Medium (container isolation) | Medium | Accept with monitoring |
| RR-002 | Insider threat (admin) | High | High (audit + 4-eyes) | Low | Accept |
| RR-003 | Supply chain attack (PyPI) | Medium | High (pinned deps, hash check) | Low | Accept |
| RR-004 | Regex ReDoS bypass | Medium | High (timeout + static analysis) | Low | Accept |
| RR-005 | Cross-tenant via K8s misconfig | Medium | High (NetworkPolicy + admission) | Low | Accept |
| RR-006 | PII leakage in logs | Medium | High (structured logging + scrubbing) | Low | Accept |
| RR-007 | Model extraction via API | Low | High (rate limit + no model access) | Very Low | Accept |
| RR-008 | Availability: Single region | Medium | Medium (backup + DR plan) | Medium | Accept (cost constraint) |

---

## 11. Security Testing Requirements

| Test Type | Frequency | Scope | Tool |
|-----------|-----------|-------|------|
| SAST | Every PR | All Python code | Bandit, Semgrep, Ruff |
| SCA | Every PR | All dependencies | Safety, pip-audit, Dependabot |
| Container Scan | Every Build | Worker images | Trivy, Grype |
| DAST | Monthly | API endpoints | OWASP ZAP |
| Penetration Test | Quarterly | Full stack | External firm |
| Chaos Engineering | Monthly | K8s, workers, queue | Litmus, Chaos Mesh |
| Dependency Review | Weekly | requirements.txt | pipdeptree, deptry |
| Secret Scan | Every Commit | Git history | TruffleHog, GitLeaks |
| License Scan | Every PR | All dependencies | pip-licenses, FOSSA |

---

## 12. Incident Response Playbooks

### 12.1 Suspected Data Breach
1. **Detect**: Alert from audit log anomaly, SIEM, or user report
2. **Contain**: Revoke affected API keys, isolate affected tenant namespace
3. **Investigate**: Query audit logs for access patterns, check MinIO access logs
4. **Eradicate**: Rotate all secrets, patch vulnerability
5. **Recover**: Restore from verified backup, verify data integrity
6. **Lessons Learned**: Update threat model, improve detection

### 12.2 Policy Tampering Detected
1. **Detect**: Policy hash mismatch at evaluation time, Git signature verification failure
2. **Contain**: Freeze policy store, block evaluations for affected tenant
3. **Investigate**: Git log analysis, identify compromised key/commit
4. **Eradicate**: Revert to last known good policy, rotate signing keys
5. **Recover**: Re-evaluate affected calls with correct policy
6. **Lessons Learned**: Strengthen policy signing enforcement

### 12.3 Worker Compromise
1. **Detect**: Anomalous worker behavior (CPU, network, file access)
2. **Contain**: Cordon node, terminate pod, revoke worker SPIFFE identity
3. **Investigate**: Container forensics, check for lateral movement
4. **Eradicate**: Rebuild worker image from clean base, rotate all secrets
5. **Recover**: Reschedule jobs, verify evaluation integrity
6. **Lessons Learned**: Improve container hardening, runtime monitoring

---

## 13. Threat Model Review Checklist

- [ ] All external interfaces identified and analyzed
- [ ] All trust boundaries documented with controls
- [ ] STRIDE analysis complete for each component
- [ ] Attack trees for high-value assets
- [ ] MITRE ATT&CK mapping for detection rules
- [ ] Privacy impact assessment for PII
- [ ] Compliance mapping to SOC 2, GDPR, ISO 27001
- [ ] Residual risks documented and accepted
- [ ] Security testing plan defined
- [ ] Incident response playbooks for top 5 scenarios
- [ ] Review scheduled: 30 days after implementation start

---

*End of Threat Model Document*