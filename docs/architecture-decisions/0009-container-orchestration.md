# ADR-0009: Container Orchestration: K3s (Dev) / K8s (Prod)

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer

## Context

VoiceGuard needs container orchestration for worker scaling, service discovery, and self-healing. Requirements: on-premises, lightweight for dev, production-grade for prod, no paid cloud services.

## Decision

- **Development**: **K3s** (single-node, < 100MB binary, SQLite datastore)
- **Production**: **Standard Kubernetes (kubeadm)** with etcd cluster

Both use same manifests (Helm charts / Kustomize) for consistency.

## Alternatives Considered

### Alternative 1: Docker Compose Only
- **Pros**: Simple, no cluster overhead
- **Cons**: No auto-scaling, no self-healing, single host

### Alternative 2: Nomad
- **Pros**: Simpler than K8s, HashiCorp ecosystem
- **Cons**: Smaller ecosystem, less tooling

### Alternative 3: K3s for Both Dev and Prod
- **Pros**: Consistent, lighter weight
- **Cons**: SQLite datastore not HA, limited for production scale

### Alternative 4: Managed K8s (EKS, GKE, AKS)
- **Pros**: Fully managed
- **Cons**: **Violates constraint** - no paid cloud services

## Consequences

### Positive
- K3s: fast startup, low resource, same API as K8s
- Standard K8s: HA control plane, etcd, production support
- Same manifests: dev/prod parity
- Rich ecosystem: Helm, Operators, CNI/CSI

### Negative
- K8s complexity (mitigated by K3s for dev)
- Need CNI (Cilium/Calico) and CSI (local-path/LVM)
- Certificate management (cert-manager)

### Risks
- **Risk**: K8s operational burden
- **Mitigation**: GitOps (ArgoCD/Flux), runbooks, training