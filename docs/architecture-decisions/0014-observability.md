# ADR-0014: Observability: Prometheus + Grafana + Loki + OpenTelemetry

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, Systems Reliability Engineer

## Context

VoiceGuard needs comprehensive observability for 100K calls/day: metrics, logs, traces, and alerting. Requirements: self-hosted, no paid cloud services, open standards.

## Decision

Use the **Prometheus ecosystem** with **OpenTelemetry** instrumentation:

| Component | Tool | Purpose |
|-----------|------|---------|
| Metrics | Prometheus + Alertmanager | Time-series, alerting |
| Visualization | Grafana | Dashboards |
| Logs | Loki + Promtail | Log aggregation |
| Traces | Tempo + OpenTelemetry Collector | Distributed tracing |
| Instrumentation | OpenTelemetry Python SDK | Auto-instrumentation |

Architecture:
```
Services (FastAPI, Workers, Evaluator)
    │
    ├── OTel SDK → OTel Collector
    │                    │
    │                    ├── Prometheus (metrics)
    │                    ├── Loki (logs)
    │                    └── Tempo (traces)
    │
    └── Promtail → Loki (legacy logs)
```

Key metrics:
- `voiceguard_calls_total` (counter: ingested, queued, completed, failed)
- `voiceguard_processing_duration_seconds` (histogram: by stage)
- `voiceguard_evaluation_duration_seconds` (histogram)
- `voiceguard_queue_depth` (gauge: by priority, tenant)
- `voiceguard_worker_heartbeat` (gauge)
- `voiceguard_invariant_violations_total` (counter: by invariant)
- `voiceguard_ai_augmentation_total` (counter)

## Alternatives Considered

### Alternative 1: Datadog / New Relic / Grafana Cloud
- **Pros**: Managed, full features
- **Cons**: **Violates constraint** - paid cloud services

### Alternative 2: ELK Stack (Elasticsearch, Logstash, Kibana)
- **Pros**: Mature, powerful
- **Cons**: Resource heavy (JVM), complex

### Alternative 3: Custom Solution
- **Pros**: Tailored
- **Cons**: Reinventing wheel, maintenance burden

## Consequences

### Positive
- Industry standard, rich ecosystem
- OpenTelemetry: vendor-neutral, auto-instrumentation
- Grafana: excellent dashboards, alerting UI
- Loki: cost-effective log storage (compressed chunks)
- Tempo: integrated with Grafana, TraceQL

### Negative
- Multiple components to operate
- Resource usage (Prometheus TSDB, Loki chunks)
- Trace sampling needed at scale

### Risks
- **Risk**: Observability stack becomes SPOF
- **Mitigation**: Run on separate nodes, HA for Prometheus (Thanos/Cortex future)