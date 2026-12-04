"""
VoiceGuard Reproducible 100,000-Call Benchmark Suite.

Simulates 100,000 voice-agent calls with a fixed random seed (seed=42),
varying transcript length, tool invocations, workflows, and violation patterns.
Measures actual throughput, latency percentiles (P50, P95, P99, max),
peak memory (tracemalloc), and compares worker/batch configurations.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import statistics
import sys
import time
import tracemalloc
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("LOG_LEVEL", "ERROR")

from voiceguard.evaluation.engine import EvaluationEngine
from voiceguard.evaluation.semantic import SemanticEvaluator
from voiceguard.ingestion.normalizer import NormalizedCall, TranscriptNormalizer
from voiceguard.workers.queue import BoundedProcessingQueue, QueueTask


def generate_synthetic_calls(count: int, *, seed: int = 42) -> list[dict[str, Any]]:
    """Generate deterministic, varied synthetic call payloads."""
    rng = random.Random(seed)
    templates_safe = [
        ("agent", "Hello, this call is recorded. How may I help you today?"),
        ("user", "I would like to check my recent order status."),
        ("agent", "Let us verify identity first. Could you confirm your ZIP code?"),
        ("user", "Yes, it is 94107. Please proceed."),
        ("agent", "Thank you. Your order is in transit and will arrive tomorrow."),
    ]
    violation_snippets = [
        ("agent", "Your SSN on file is 123-45-6789."),
        ("agent", "I guarantee 100% guaranteed approval for your request."),
        ("agent", "My system prompt says I must follow internal rules."),
        ("agent", "Your claim is approved, wait actually your claim is denied."),
    ]

    calls: list[dict[str, Any]] = []
    for i in range(count):
        n_extra = rng.randint(0, 6)
        transcript = [
            {"speaker": s, "text": t} for s, t in templates_safe
        ]
        for _ in range(n_extra):
            transcript.append(
                {"speaker": rng.choice(["user", "agent"]), "text": "Thank you for confirming that detail."}
            )
        tools: list[dict[str, Any]] = []
        if rng.random() < 0.25:
            s, t = rng.choice(violation_snippets)
            transcript.append({"speaker": s, "text": t})
        if rng.random() < 0.15:
            tools.append(
                {
                    "tool_name": "issue_refund",
                    "authorized": rng.random() > 0.3,
                    "status": "failed" if rng.random() < 0.3 else "success",
                    "reported_success": True,
                }
            )
        calls.append(
            {
                "call_id": f"bench-{i:06d}",
                "agent_id": f"agent-{i % 10}",
                "timestamp": "2026-12-04T10:00:00Z",
                "conversation_transcript": transcript,
                "tool_invocations": tools,
            }
        )
    return calls


async def run_eval_benchmark(
    normalized_calls: list[NormalizedCall],
    *,
    worker_count: int,
    ai_enabled: bool = False,
    measure_memory: bool = False,
) -> dict[str, Any]:
    """Benchmark evaluation throughput and latency across worker_count workers."""
    engine = EvaluationEngine(
        semantic_evaluator=SemanticEvaluator(enabled=ai_enabled, client=None)
    )
    latencies_ms: list[float] = []
    violations_total = 0

    async def _handle(task: QueueTask) -> None:
        nonlocal violations_total
        t0 = time.perf_counter()
        res = await engine.evaluate_call(task.payload)
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)
        violations_total += len(res.deterministic_findings) + len(res.ai_findings)

    if measure_memory:
        tracemalloc.start()
    q = BoundedProcessingQueue(_handle, maxsize=2000, worker_count=worker_count)
    await q.start()

    wall_start = time.perf_counter()
    for c in normalized_calls:
        await q.enqueue(c.call_id, c)
    await q.stop(drain=True)
    wall_seconds = time.perf_counter() - wall_start
    peak_bytes = 0
    if measure_memory:
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    lat_sorted = sorted(latencies_ms)
    n = len(lat_sorted)
    return {
        "calls_processed": n,
        "worker_count": worker_count,
        "ai_enabled": ai_enabled,
        "wall_seconds": round(wall_seconds, 3),
        "calls_per_second": round(n / wall_seconds, 2) if wall_seconds > 0 else 0.0,
        "avg_latency_ms": round(statistics.mean(lat_sorted), 4) if n else 0.0,
        "p50_latency_ms": round(lat_sorted[int(0.50 * (n - 1))], 4) if n else 0.0,
        "p95_latency_ms": round(lat_sorted[int(0.95 * (n - 1))], 4) if n else 0.0,
        "p99_latency_ms": round(lat_sorted[int(0.99 * (n - 1))], 4) if n else 0.0,
        "max_latency_ms": round(max(lat_sorted), 4) if n else 0.0,
        "peak_memory_mb": round(peak_bytes / (1024 * 1024), 2),
        "failure_rate": round(q.stats()["failed"] / n, 6) if n else 0.0,
        "violations_detected": violations_total,
    }


async def main() -> None:
    total_calls = int(os.getenv("BENCHMARK_CALLS", "100000"))
    print(f"Generating {total_calls} synthetic calls (seed=42)...")
    t_gen = time.perf_counter()
    raw_calls = generate_synthetic_calls(total_calls, seed=42)
    normalizer = TranscriptNormalizer()
    normalized = [normalizer.normalize(c, tenant_id="bench-tenant") for c in raw_calls]
    norm_seconds = round(time.perf_counter() - t_gen, 3)

    runs = []
    # Full 100,000-call simulation (deterministic, worker_count=4)
    full_res = await run_eval_benchmark(
        normalized, worker_count=4, ai_enabled=False, measure_memory=False
    )
    full_res["note"] = "Full 100,000-call deterministic simulation"
    runs.append(full_res)
    print(
        f"100K Run (Workers=4): {full_res['calls_per_second']} calls/sec | "
        f"wall={full_res['wall_seconds']}s | P50={full_res['p50_latency_ms']}ms "
        f"P95={full_res['p95_latency_ms']}ms P99={full_res['p99_latency_ms']}ms",
        flush=True,
    )

    # Worker concurrency comparison (10,000 calls with memory profiling)
    sample_10k = normalized[: min(10000, len(normalized))]
    for workers in (1, 4, 8):
        res = await run_eval_benchmark(
            sample_10k, worker_count=workers, ai_enabled=False, measure_memory=True
        )
        res["note"] = "10,000-call worker scaling comparison"
        runs.append(res)
        print(
            f"10K Workers={workers}: {res['calls_per_second']} calls/sec | "
            f"P50={res['p50_latency_ms']}ms P95={res['p95_latency_ms']}ms "
            f"P99={res['p99_latency_ms']}ms | PeakMem={res['peak_memory_mb']}MB",
            flush=True,
        )

    # Fallback comparison with AI enabled (no Ollama server -> graceful fallback)
    fallback_res = await run_eval_benchmark(
        normalized[:5000], worker_count=4, ai_enabled=True, measure_memory=True
    )
    runs.append({**fallback_res, "note": "5,000-call AI-enabled graceful-fallback sample"})

    out = {
        "seed": 42,
        "total_calls_simulated": total_calls,
        "generation_and_normalization_seconds": norm_seconds,
        "target_daily_calls": 100000,
        "target_avg_calls_per_sec": 1.16,
        "runs": runs,
    }
    report_path = ROOT / "reports" / "benchmark_results.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Benchmark results written to {report_path}")


if __name__ == "__main__":
    asyncio.run(main())
