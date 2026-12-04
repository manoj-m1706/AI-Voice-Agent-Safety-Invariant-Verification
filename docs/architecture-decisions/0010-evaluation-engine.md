# ADR-0010: Evaluation Engine: Pure Python Deterministic Functions

**Date**: 2026-12-04
**Status**: accepted
**Deciders**: Principal Architect, AI Safety Engineer, Senior Python Engineer

## Context

The deterministic evaluation of conversations against safety policies is the core safety function. It must be:
- Pure: no side effects, no I/O, no external calls
- Deterministic: same inputs → same outputs always
- Verifiable: static analysis can confirm purity
- Fast: < 500ms per call at p99
- Extensible: support multiple rule types

## Decision

Implement the deterministic evaluator as a **standalone Python package** with:
- Zero external dependencies (stdlib only: `re`, `json`, `dataclasses`, `enum`, `typing`)
- Pure functions: `evaluate(transcript, policy, config) -> EvaluationResult`
- No database, no network, no filesystem, no time, no random
- Compiled policy format for fast execution
- Property-based testing for determinism verification

Architecture:
```
voiceguard-evaluator/
├── pyproject.toml          # No dependencies except python>=3.12
├── src/voiceguard_evaluator/
│   ├── __init__.py
│   ├── models.py           # Transcript, Policy, Violation, Evidence, Result
│   ├── compiler.py         # Policy YAML/Rego → CompiledPolicy
│   ├── evaluator.py        # Pure evaluation logic
│   ├── rules/
│   │   ├── regex.py
│   │   ├── keyword.py
│   │   ├── entity.py
│   │   ├── structural.py
│   │   └── temporal.py
│   └── invariants.py       # Invariant verification
└── tests/
    ├── test_determinism.py # Property-based: same input → same output
    ├── test_purity.py      # Static: no forbidden imports
    └── test_rules.py       # Rule-specific tests
```

## Alternatives Considered

### Alternative 1: Embedded in Main Application
- **Pros**: Simpler deployment
- **Cons**: Harder to verify purity, accidental I/O creep, coupling

### Alternative 2: WebAssembly (WASM) Module
- **Pros**: Sandboxed, language-agnostic, strong isolation
- **Cons**: Tooling immaturity, debugging difficulty, Rego not in WASM

### Alternative 3: OPA (Open Policy Agent) as Library
- **Pros**: Mature Rego engine
- **Cons**: Go dependency, not pure Python, Rego non-determinism risks

## Consequences

### Positive
- Strongest possible determinism guarantee
- Can run in completely isolated environment (no network, no fs)
- Static analysis (bandit, custom AST) can verify purity in CI
- Easy to test exhaustively with property-based testing
- Reproducibility guaranteed by design
- Can be distributed as standalone wheel for auditors

### Negative
- No access to external data during evaluation (by design)
- Policy must be fully compiled before evaluation
- Rego rules run in separate process (not pure Python)

### Risks
- **Risk**: Developer accidentally adds I/O to evaluator
- **Mitigation**: CI gate: `bandit -r src/voiceguard_evaluator` + custom purity check (AST scan for forbidden imports)