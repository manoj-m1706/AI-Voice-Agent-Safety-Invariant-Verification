"""
Performance tests verifying throughput and latency bounds on a synthetic workload.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from benchmark import generate_synthetic_calls, run_eval_benchmark  # noqa: E402
from voiceguard.ingestion.normalizer import TranscriptNormalizer  # noqa: E402


@pytest.mark.asyncio
async def test_synthetic_throughput_exceeds_daily_rate():
    raw = generate_synthetic_calls(500, seed=42)
    normalizer = TranscriptNormalizer()
    normalized = [normalizer.normalize(c, tenant_id="perf-tenant") for c in raw]
    res = await run_eval_benchmark(normalized, worker_count=4, ai_enabled=False)

    assert res["calls_processed"] == 500
    assert res["failure_rate"] == 0.0
    # Must comfortably exceed 100K/day average (~1.16 calls/sec)
    assert res["calls_per_second"] > 50.0
    assert res["p99_latency_ms"] < 500.0
