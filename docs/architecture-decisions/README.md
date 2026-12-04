# Architecture Decision Records (ADRs)

**Project**: VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform

---

## ADR Index

| ADR | Title | Status | Date | Supersedes |
|-----|-------|--------|------|------------|
| [0001](0001-language-runtime.md) | Language and Runtime: Python 3.12 | Accepted | 2026-12-04 | — |
| [0002](0002-api-framework.md) | API Framework: FastAPI | Accepted | 2026-12-04 | — |
| [0003](0003-asr-engine.md) | ASR Engine: Whisper.cpp (Local) | Proposed | 2026-12-04 | — |
| [0004](0004-diarization.md) | Speaker Diarization: pyannote.audio with VAD Fallback | Proposed | 2026-12-04 | — |
| [0005](0005-message-queue.md) | Message Queue: Redis Streams | Proposed | 2026-12-04 | — |
| [0006](0006-metadata-database.md) | Metadata Database: PostgreSQL with RLS | Proposed | 2026-12-04 | — |
| [0007](0007-object-storage.md) | Object Storage: MinIO (S3-Compatible) | Proposed | 2026-12-04 | — |
| [0008](0008-policy-language.md) | Policy Language: Custom YAML DSL + Rego for Complex Rules | Proposed | 2026-12-04 | — |
| [0009](0009-container-orchestration.md) | Container Orchestration: K3s (Dev) / K8s (Prod) | Proposed | 2026-12-04 | — |
| [0010](0010-evaluation-engine.md) | Evaluation Engine: Pure Python Deterministic Functions | Accepted | 2026-12-04 | — |
| [0011](0011-tenant-isolation.md) | Multi-Tenant Isolation: Defense in Depth | Proposed | 2026-12-04 | — |
| [0012](0012-ai-augmentation.md) | AI Semantic Augmentation: Advisory Only, Local LLM | Proposed | 2026-12-04 | — |
| [0013](0013-report-generation.md) | Report Generation: WeasyPrint (HTML→PDF) | Proposed | 2026-12-04 | — |
| [0014](0014-observability.md) | Observability: Prometheus + Grafana + Loki + OpenTelemetry | Proposed | 2026-12-04 | — |
| [0015](0015-secrets-management.md) | Secrets Management: Sealed Secrets + Vault | Proposed | 2026-12-04 | — |

---

## ADR Template

```markdown
# ADR-NNNN: [Decision Title]

**Date**: YYYY-MM-DD
**Status**: proposed | accepted | deprecated | superseded by ADR-NNNN
**Deciders**: [names/roles]

## Context

[2-5 sentences describing the situation, constraints, and forces at play]

## Decision

[1-3 sentences stating the decision clearly]

## Alternatives Considered

### Alternative 1: [Name]
- **Pros**: [benefits]
- **Cons**: [drawbacks]
- **Why not**: [specific reason this was rejected]

### Alternative 2: [Name]
- **Pros**: [benefits]
- **Cons**: [drawbacks]
- **Why not**: [specific reason this was rejected]

## Consequences

### Positive
- [benefit 1]
- [benefit 2]

### Negative
- [trade-off 1]
- [trade-off 2]

### Risks
- [risk and mitigation]
```

---

## Status Definitions

- **proposed**: Decision is under discussion, not yet committed
- **accepted**: Decision is in effect and being followed
- **deprecated**: Decision is no longer relevant (e.g., feature removed)
- **superseded**: A newer ADR replaces this one (always link the replacement)

---

## Process

1. Create ADR from template when architectural decision is needed
2. Discuss with team/stakeholders
3. Update status to `accepted` when consensus reached
4. Link from relevant documentation (requirements, architecture, threat model)
5. If superseded, create new ADR and update both `Status` fields