# ADR-0006: Metadata Database: PostgreSQL with RLS

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer

## Context

VoiceGuard needs to store call metadata, evaluation results, audit logs, and tenant configuration. Requirements: ACID, multi-tenant isolation, complex queries, JSON support, no paid cloud services.

## Decision

Use **PostgreSQL 16+** with Row-Level Security (RLS) for all metadata storage.

Schema:
- `tenants` - tenant configuration
- `calls` - call metadata + status
- `evaluations` - evaluation results (JSONB)
- `audit_log` - immutable append-only log with hash chaining
- `policies` - policy versions per tenant
- `users` - admin users

RLS policy: `tenant_id = current_setting('app.current_tenant_id')` on all tenant-scoped tables.

## Alternatives Considered

### Alternative 1: SQLite
- **Pros**: Embedded, zero config, portable
- **Cons**: No concurrent writers, no RLS, no network access, scaling limits

### Alternative 2: MongoDB
- **Pros**: Flexible schema, horizontal scaling
- **Cons**: No ACID transactions (pre-4.0), no RLS equivalent, eventual consistency

### Alternative 3: CockroachDB
- **Pros**: Distributed SQL, strong consistency
- **Cons**: More complex, overkill for single-region

### Alternative 4: Cloud Managed (RDS, Cloud SQL)
- **Pros**: Managed, scalable
- **Cons**: **Violates constraint** - no paid cloud services

## Consequences

### Positive
- Mature, battle-tested, excellent tooling
- RLS provides database-enforced tenant isolation
- JSONB for flexible evaluation results
- Advisory locks for distributed coordination
- Logical replication for backup/DR
- Rich extension ecosystem (pgvector for embeddings future)

### Negative
- Operational overhead (backups, vacuum, monitoring)
- Connection pooling required (PgBouncer)
- Single-writer for audit_log (append-only)

### Risks
- **Risk**: RLS policy bypass via SQL injection
- **Mitigation**: Parameterized queries only, least-privilege roles, security audit