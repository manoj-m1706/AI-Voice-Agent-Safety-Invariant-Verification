# ADR-0015: Secrets Management: Sealed Secrets + Vault

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer, Security Engineer

## Context

VoiceGuard needs to manage secrets: database passwords, Redis passwords, MinIO credentials, JWT signing keys, HF tokens, TLS certificates. Requirements: GitOps-friendly, no plaintext secrets in Git, rotation support, audit trail.

## Decision

Two-tier approach:
1. **Sealed Secrets** (Bitnami) for Kubernetes-native secrets (DB passwords, API keys, tokens)
   - Encrypt with cluster public key, commit sealed secret to Git
   - Controller decrypts at deploy time
   - Supports rotation via re-encryption
2. **HashiCorp Vault** for dynamic secrets and certificate management
   - Database credentials (dynamic leases)
   - TLS certificates (PKI backend + cert-manager)
   - JWT signing keys (transit engine)
   - Audit logging

Workflow:
```
Git (SealedSecret) → K8s Controller → Secret → App
                    ↑
              Private Key (offline/air-gapped)
```

## Alternatives Considered

### Alternative 1: Kubernetes Secrets (Base64)
- **Pros**: Native, simple
- **Cons**: Base64 ≠ encryption, visible in etcd, no rotation

### Alternative 2: SOPS + Age
- **Pros**: File-based, works with any format
- **Cons**: Manual decryption step, not K8s-native

### Alternative 3: External Secrets Operator + Cloud Provider
- **Pros**: Sync from cloud secret managers
- **Cons**: **Violates constraint** - no paid cloud services

### Alternative 4: Vault Only
- **Pros**: Full features
- **Cons**: Operational complexity, not GitOps-friendly for static secrets

## Consequences

### Positive
- Sealed Secrets: GitOps native, declarative, audit trail in Git
- Vault: Dynamic credentials, short leases, PKI, audit log
- No plaintext secrets in Git or container images
- Rotation supported for both static and dynamic secrets

### Negative
- Two tools to operate
- Sealed Secrets: private key management (backup critical)
- Vault: HA setup complexity, unseal process

### Risks
- **Risk**: Sealed Secrets private key loss = cannot decrypt
- **Mitigation**: Shamir split across 3 offline locations, test restore quarterly
- **Risk**: Vault unseal keys lost
- **Mitigation**: Auto-unseal with cloud KMS (if available) or Shamir split