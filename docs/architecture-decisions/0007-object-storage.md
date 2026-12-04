# ADR-0007: Object Storage: MinIO (S3-Compatible)

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer

## Context

VoiceGuard needs to store call audio files (WAV/MP3/FLAC), generated reports (PDF/HTML/JSON), and model artifacts. Requirements: S3-compatible API, on-premises, versioning, immutability, no paid cloud services.

## Decision

Use **MinIO** in distributed mode (4+ nodes for erasure coding) for all object storage.

Bucket structure:
- `voiceguard-audio/{tenant_id}/{call_id}/{sha256}.wav` - immutable audio
- `voiceguard-reports/{tenant_id}/{call_id}/report.{json,html,pdf}` - reports
- `voiceguard-models/{model_name}/{version}/` - ML models
- `voiceguard-exports/{tenant_id}/{date}/` - bulk exports

Object Lock (WORM) enabled on audio and report buckets with governance mode.

## Alternatives Considered

### Alternative 1: Ceph RGW
- **Pros**: Battle-tested, scales to exabytes
- **Cons**: Complex deployment, higher resource overhead

### Alternative 2: SeaweedFS
- **Pros**: Simple, fast, Kubernetes-native
- **Cons**: Less mature S3 API compatibility

### Alternative 3: Local Filesystem + NFS
- **Pros**: Simple
- **Cons**: No S3 API, no versioning, no Object Lock, scaling issues

### Alternative 4: Cloud S3 (AWS, GCS, Azure Blob)
- **Pros**: Managed, infinite scale
- **Cons**: **Violates constraint** - no paid cloud services

## Consequences

### Positive
- Full S3 API compatibility (use boto3/minio-py)
- Erasure coding for durability (survive 2 node failures)
- Object Lock for compliance (WORM)
- Lifecycle management for tiered storage
- Prometheus metrics built-in
- Single binary, easy deployment

### Negative
- Requires 4+ nodes for distributed mode (dev can use standalone)
- Erasure coding overhead (~50% storage)
- JVM not required (Go binary)

### Risks
- **Risk**: MinIO performance on commodity hardware
- **Mitigation**: NVMe drives, 10GbE networking, benchmark in Phase 5