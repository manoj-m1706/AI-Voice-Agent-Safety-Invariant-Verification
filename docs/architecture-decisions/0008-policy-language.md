# ADR-0008: Policy Language: Custom YAML DSL + Rego for Complex Rules

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, AI Safety Engineer

## Context

Tenants need to define safety policies for voice agent conversations. Requirements: version-controlled, human-readable, expressive enough for regex/keyword/entity/structural/temporal rules, deterministic evaluation.

## Decision

Two-tier policy language:
1. **Custom YAML DSL** for common rules (regex, keyword, entity, structural, temporal) - covers 90% of use cases
2. **Rego (OPA)** for complex logic requiring cross-utterance reasoning, aggregations, or custom functions

Both compiled to internal `CompiledPolicy` format for the deterministic evaluator.

YAML example:
```yaml
version: "1.0"
rules:
  - id: "pii-ssn"
    name: "SSN Detection"
    severity: "CRITICAL"
    type: "REGEX"
    pattern: "\\b\\d{3}-\\d{2}-\\d{4}\\b"
    description: "Detects US Social Security Numbers"
  
  - id: "agent-disclosure"
    name: "Required Disclosure"
    severity: "HIGH"
    type: "TEMPORAL"
    condition:
      within_seconds: 30
      from_start: true
    pattern: "this call is being recorded"
    speaker: "AGENT"
```

Rego example for complex rules:
```rego
package voiceguard.policy

violation[msg] {
    # Agent interrupted caller more than 3 times
    count := count(interruptions)
    count > 3
    msg := sprintf("Agent interrupted caller %d times", [count])
}

interruptions[i] {
    u := input.utterances[i]
    u.speaker == "AGENT"
    u.is_interruption == true
}
```

## Alternatives Considered

### Alternative 1: Pure Rego/OPA
- **Pros**: Powerful, mature, formal semantics
- **Cons**: Steep learning curve for tenants, overkill for simple rules

### Alternative 2: Pure Custom DSL
- **Pros**: Simple, tailored
- **Cons**: Limited expressiveness, custom parser maintenance

### Alternative 3: SQL-based Rules
- **Pros**: Familiar, expressive
- **Cons**: Not designed for streaming/text evaluation

### Alternative 4: JSON Schema / CEL
- **Pros**: Standard, Google-backed
- **Cons**: Less expressive for temporal/structural rules

## Consequences

### Positive
- YAML accessible to non-programmers (compliance teams)
- Rego available for power users
- Both version-controlled in Git
- Compiled to same internal representation
- Deterministic evaluation guaranteed

### Negative
- Two languages to support
- Rego evaluation adds latency (separate process)
- Migration path needed if DSL evolves

### Risks
- **Risk**: Rego policy non-determinism (time, random)
- **Mitigation**: OPA config: `strict-builtin-errors: true`, disable `time.now_ns`, `crypto.random_bytes`