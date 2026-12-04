# ADR-0011: Multi-Tenant Isolation: Defense in Depth

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer, Security Engineer

## Context

VoiceGuard is a multi-tenant platform where each tenant's call data, policies, and evaluations must be completely isolated. A breach of tenant isolation is a CRITICAL severity incident.

## Decision

Implement **defense in depth** tenant isolation across all layers:

| Layer | Mechanism | Enforcement |
|-------|-----------|-------------|
| **Network** | K8s NetworkPolicies + Cilium | Deny-all by default, explicit allow per namespace |
| **Compute** | K8s Namespaces + ResourceQuotas | CPU/memory limits, pod isolation |
| **API** | JWT with tenant_id claim + middleware | Validate on every request |
| **Application** | Tenant-scoped repository pattern | All queries filtered by tenant_id |
| **Database** | PostgreSQL Row-Level Security | `tenant_id = current_setting('app.current_tenant_id')` |
| **Cache** | Redis ACL per tenant + key prefixes | `tenant:{id}:*` pattern |
| **Queue** | Redis Streams per tenant + consumer groups | `queue:*:tenant:{id}` |
| **Storage** | MinIO bucket policies per tenant prefix | `tenant/{id}/*` condition |
| **Policy** | Git branches per tenant + signed commits | Branch protection, GPG verify |

## Alternatives Considered

### Alternative 1: Single Database, Application-Level Filtering Only
- **Pros**: Simpler schema
- **Cons**: Single bug = total isolation failure

### Alternative 2: Separate Database Per Tenant
- **Pros**: Strongest isolation
- **Cons**: Operational nightmare at 1000+ tenants

### Alternative 3: Row-Level Security Only
- **Pros**: Database-enforced
- **Cons**: Application bugs can still leak via other layers

## Consequences

### Positive
- No single point of failure for isolation
- Each layer independently auditable
- Complies with SOC 2, GDPR requirements
- Tenant can't "see" other tenants even with compromised API key

### Negative
- Operational complexity (1000+ namespaces, ACLs, policies)
- Cross-tenant analytics require explicit aggregation service
- Debugging harder (must impersonate tenant context)

### Risks
- **Risk**: K8s NetworkPolicy misconfiguration allows cross-tenant traffic
- **Mitigation**: Cilium policy audit in CI, default-deny, integration tests
- **Risk**: RLS policy bypass via SET command
- **Mitigation**: Revoke `SET` on `app.current_tenant_id` for app role, only middleware can set