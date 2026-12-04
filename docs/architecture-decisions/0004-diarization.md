# ADR-0004: Speaker Diarization: pyannote.audio with VAD Fallback

**Date**: 2026-12-04
**Status**: proposed
**Deciders**: Principal Architect, AI Safety Engineer

## Context

VoiceGuard needs to distinguish agent vs caller speech for accurate policy evaluation. Hardware: CPU-only (Intel Iris Xe). Constraint: no paid cloud APIs. pyannote.audio requires HuggingFace token for pretrained models.

## Decision

Primary: **pyannote.audio 3.x** with pretrained speaker diarization pipeline (requires HF token).
Fallback: **WebRTC VAD + simple clustering** (no HF token, lower quality).

## Alternatives Considered

### Alternative 1: pyannote.audio Only
- **Pros**: State-of-the-art diarization, active development
- **Cons**: HF token required (licensing), model download at runtime, heavier CPU usage

### Alternative 2: VAD Only (WebRTC VAD / Silero VAD)
- **Pros**: No external dependencies, fast, lightweight, no licensing
- **Cons**: No speaker identification, only speech/non-speech

### Alternative 3: NVIDIA NeMo
- **Pros**: Good diarization, Apache 2.0
- **Cons**: PyTorch dependency, GPU-oriented, heavier

### Alternative 4: SpeechBrain
- **Pros**: PyTorch-based, flexible
- **Cons**: GPU-oriented, complex setup

## Consequences

### Positive
- pyannote provides speaker labels (SPEAKER_00, SPEAKER_01) for agent/caller mapping
- VAD fallback ensures system works without HF token
- Both run on CPU

### Negative
- HF token management (store in Vault/Sealed Secrets)
- pyannote models ~500MB download
- Two code paths to maintain

### Risks
- **Risk**: HF token expires or model access revoked
- **Mitigation**: Pre-download models in CI, vendor in container image, VAD fallback always available
- **Risk**: Diarization accuracy poor on short calls or noisy audio
- **Mitigation**: Confidence scoring, flag low-confidence for manual review