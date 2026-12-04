# ADR-0003: ASR Engine: Whisper.cpp (Local)

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, AI Safety Engineer

## Context

VoiceGuard must transcribe 100,000 calls/day (avg 5-10 min each) with no paid cloud APIs. Hardware: Intel Iris Xe integrated graphics (no GPU). Requirements: CPU-optimized, local-only, deterministic-ish output, support for English primarily.

## Decision

Use **Whisper.cpp** (C++ port of OpenAI Whisper with GGML quantization) as the primary ASR engine, accessed via Python bindings (whisper-cpp-python or custom subprocess wrapper).

Model: **base.en** (74M params, ~142MB quantized) as starting point, with option to use small.en (244M, ~466MB) if accuracy requires.

## Alternatives Considered

### Alternative 1: OpenAI Whisper (Python, PyTorch)
- **Pros**: Official, easy to use, full model support
- **Cons**: PyTorch overhead, slower on CPU, larger memory footprint, GPU-oriented

### Alternative 2: faster-whisper (CTranslate2)
- **Pros**: Faster than PyTorch Whisper, good CPU performance
- **Cons**: Still Python/PyTorch dependency chain, less optimized than pure GGML

### Alternative 3: Vosk/Kaldi
- **Pros**: Very fast, small models, offline
- **Cons**: Lower accuracy than Whisper, English models less current

### Alternative 4: Cloud ASR (AWS Transcribe, Google Speech-to-Text, Azure)
- **Pros**: Best accuracy, managed, scalable
- **Cons**: **Violates constraint** - no paid cloud APIs, data leaves premises

## Consequences

### Positive
- Pure C++/GGML: minimal dependencies, fast on CPU
- Quantized models (INT8/INT4) fit in CPU cache
- Deterministic inference (fixed seed, no sampling)
- No PyTorch/CUDA dependency chain
- MIT license, commercially usable
- Active development, regular updates

### Negative
- Python bindings less mature than PyTorch Whisper
- Model management manual (download, verify, version)
- Streaming/real-time support requires custom implementation
- Limited to Whisper model architectures

### Risks
- **Risk**: Whisper.cpp base model too slow on Iris Xe for 100K calls/day
- **Mitigation**: Benchmark in Phase 2; fallback to tiny.en (39M params) if needed; batch processing; model quantization to INT4
- **Risk**: Python binding segfaults or memory leaks
- **Mitigation**: Use subprocess isolation (separate process per transcription) with timeout; monitor memory