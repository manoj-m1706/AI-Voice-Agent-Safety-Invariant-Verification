# ADR-0005: Message Queue: Redis Streams

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer

## Context

VoiceGuard needs async processing queue for 100K calls/day with priority levels (realtime, batch, backfill). Requirements: persistence, consumer groups, priority support, no paid cloud services.

## Decision

Use **Redis Streams** as the message queue backbone.

Structure:
- Stream per priority: `queue:high`, `queue:normal`, `queue:low`
- Consumer groups per worker pool
- Tenant partitioning via stream key: `queue:{priority}:tenant:{tenant_id}`
- Dead letter stream: `queue:dlq`

## Alternatives Considered

### Alternative 1: RabbitMQ
- **Pros**: Mature, complex routing, priority queues native, management UI
- **Cons**: Additional infrastructure, Erlang runtime, more complex operations

### Alternative 2: Apache Kafka
- **Pros**: High throughput, log retention, replay
- **Cons**: Overkill for 100K/day, JVM, ZooKeeper/KRaft complexity

### Alternative 3: PostgreSQL LISTEN/NOTIFY + SKIP LOCKED
- **Pros**: No extra infrastructure, ACID
- **Cons**: No priority queues, limited scaling, polling overhead

### Alternative 4: Redis Lists (LPUSH/BRPOP)
- **Pros**: Simple, fast
- **Cons**: No consumer groups, no persistence guarantees, no message IDs

## Consequences

### Positive
- Single Redis instance for queue + cache + rate limiting
- Native consumer groups for exactly-once processing
- Stream trimming for retention control
- Built-in blocking reads (XREAD BLOCK)
- Priority via separate streams
- Lua scripting for atomic operations

### Negative
- Redis single-threaded (mitigated by clustering if needed)
- Memory-bound (monitor usage, eviction policies)
- No native delayed/scheduled messages (use sorted set for scheduling)

### Risks
- **Risk**: Redis OOM under burst load
- **Mitigation**: `maxmemory-policy allkeys-lru`, stream `MAXLEN`, monitoring alerts