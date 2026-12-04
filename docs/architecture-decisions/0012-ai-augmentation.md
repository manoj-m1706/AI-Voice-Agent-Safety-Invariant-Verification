# ADR-0012: AI Semantic Augmentation: Advisory Only, Local LLM

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, AI Safety Engineer

## Context

Deterministic evaluation catches pattern-based violations but misses semantic nuances (sarcasm, implied threats, social engineering). AI can augment but must never override safety-critical findings.

## Decision

**AI augmentation is optional, advisory-only, and runs locally.**

Architecture:
- Disabled by default per tenant (opt-in)
- Runs AFTER deterministic evaluation + invariant verification
- Uses local LLM via Ollama (Llama 3.1 8B or smaller)
- Findings marked with `source: "ai"` and `advisory: true`
- Can ADD violations but NEVER modify/remove deterministic ones
- Confidence threshold (default 0.8) for inclusion

```python
# Hard-coded rule in augmentation merger
def merge_ai_findings(det_result: EvaluationResult, ai_result: AIResult) -> EvaluationResult:
    critical_evidence = {e.utterance_id for v in det_result.violations 
                         if v.severity == Severity.CRITICAL 
                         for e in v.evidence}
    
    for ai_violation in ai_result.violations:
        # Never touch utterances with CRITICAL violations
        if any(e.utterance_id in critical_evidence for e in ai_violation.evidence):
            continue
        # Only add if confidence high enough
        if ai_violation.confidence >= CONFIG.ai_confidence_threshold:
            ai_violation.advisory = True
            ai_violation.source = "ai"
            det_result.violations.append(ai_violation)
    
    det_result.ai_augmentation = AIResultSummary(
        model=ai_result.model,
        violations_added=len(added),
        confidence_scores=[v.confidence for v in added]
    )
    return det_result
```

## Alternatives Considered

### Alternative 1: AI-First Evaluation
- **Pros**: Catches more nuanced violations
- **Cons**: **Violates INV-002/003** - non-deterministic, can be wrong

### Alternative 2: Cloud LLM (OpenAI, Anthropic)
- **Pros**: Better models
- **Cons**: **Violates constraint** - no paid APIs, data leaves premises

### Alternative 3: No AI Augmentation
- **Pros**: Simpler, fully deterministic
- **Cons**: Misses semantic violations

## Consequences

### Positive
- Safety invariants protected by architecture
- Local inference: no data leaves, no API costs
- Advisory-only: auditors can filter AI findings
- Opt-in: conservative tenants unaffected

### Negative
- Local LLM quality lower than cloud (mitigated by advisory-only)
- Additional compute (GPU preferred, CPU fallback)
- Model management (download, update, version)

### Risks
- **Risk**: Local LLM hallucinates violations
- **Mitigation**: Confidence threshold, advisory flag, human review queue