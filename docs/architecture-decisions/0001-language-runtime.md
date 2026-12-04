# ADR-0001: Language and Runtime: Python 3.12

**Date**: 2026-12-04
**Status**: accepted
**Deciders**: Principal Architect, Senior Python Engineer

## Context

The Yubi Engineering Campus Challenge Problem 4 explicitly requires Python 3.12. The platform must:
- Run on CPU-only hardware (Intel Iris Xe integrated graphics)
- Use local ML models (Whisper.cpp, pyannote.audio, Ollama)
- Have no paid cloud dependencies
- Support deterministic, reproducible evaluation
- Handle 100,000 calls/day throughput

## Decision

Use **Python 3.12** as the sole runtime for all VoiceGuard components:
- Ingestion API (FastAPI)
- Processing workers
- Evaluation engine
- Report generation
- CLI tools

All dependencies pinned to specific versions in `pyproject.toml` with `--only-binary :all:` for reproducible builds.

## Alternatives Considered

### Alternative 1: Python 3.11
- **Pros**: More mature ecosystem, wider wheel availability
- **Cons**: Challenge explicitly requires 3.12; loses 3.12 performance improvements (specialized adaptive interpreter, faster startup)

### Alternative 2: Go/Rust for Performance-Critical Components
- **Pros**: Better CPU efficiency, no GIL
- **Cons**: 
  - ML ecosystem (Whisper.cpp bindings, pyannote, Presidio) is Python-first
  - Team expertise is Python
  - Deterministic evaluation easier to verify in Python
  - Adds cross-language complexity

### Alternative 3: Multiple Runtimes (Python + Node.js for API)
- **Pros**: Best tool for each job
- **Cons**: Operational complexity, duplicate logic, harder to maintain determinism guarantees

## Consequences

### Positive
- Unified language across stack simplifies hiring, debugging, testing
- Rich ML ecosystem (transformers, whisper.cpp, pyannote, Presidio)
- Pydantic v2 + FastAPI provides excellent validation and OpenAPI generation
- Type hints + mypy enable static verification of invariants

### Negative
- GIL limits CPU parallelism within single process (mitigated by multiprocessing workers)
- Higher memory usage than Go/Rust (mitigated by model quantization, worker pooling)
- Startup time slower than compiled languages (mitigated by long-running workers)

### Risks
- **Risk**: Python 3.12 wheel availability for some ML dependencies
- **Mitigation**: Use `--only-binary :all:` with manylinux2014 wheels; maintain local wheel cache; vendor critical deps if needed