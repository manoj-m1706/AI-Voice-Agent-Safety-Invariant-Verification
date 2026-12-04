"""
VoiceGuard Analytics & Audit Reporting.

Computes real database-backed metrics, violation distributions, latency
percentiles, and downloadable JSON/CSV audit reports scoped by tenant.
"""

from __future__ import annotations

import csv
import io
import uuid
from collections import Counter
from typing import Any

from sqlalchemy import select

from voiceguard.db.models import Call, CallStatus, Evaluation, EvaluationStatus


async def compute_tenant_overview(
    session: Any, tenant_id: uuid.UUID
) -> dict[str, Any]:
    """Compute real overview and distribution metrics for a tenant."""
    calls = (
        await session.execute(select(Call).where(Call.tenant_id == tenant_id))
    ).scalars().all()
    evaluations = (
        await session.execute(
            select(Evaluation)
            .join(Call, Evaluation.call_id == Call.id)
            .where(Call.tenant_id == tenant_id)
        )
    ).scalars().all()

    total_calls = len(calls)
    evaluated_calls = len(evaluations)
    failed_calls = sum(1 for c in calls if c.status == CallStatus.FAILED)
    pending_calls = sum(
        1 for c in calls if c.status in {CallStatus.PENDING, CallStatus.QUEUED, CallStatus.PROCESSING}
    )
    safe_calls = sum(1 for e in evaluations if e.status == EvaluationStatus.SAFE)
    unsafe_calls = sum(
        1
        for e in evaluations
        if e.status in {EvaluationStatus.VIOLATION, EvaluationStatus.INCOMPLETE, EvaluationStatus.ERROR}
    )

    violation_rate = (
        round((unsafe_calls / evaluated_calls) * 100.0, 2) if evaluated_calls > 0 else 0.0
    )

    category_counts: Counter[str] = Counter()
    severity_counts: Counter[str] = Counter()
    risk_counts: Counter[str] = Counter()
    latencies: list[int] = []

    for ev in evaluations:
        latencies.append(ev.duration_ms)
        ai_meta = ev.ai_augmentation or {}
        risk_level = ai_meta.get("risk_level", "unknown")
        risk_counts[risk_level] += 1
        for v in ev.violations or []:
            category_counts[str(v.get("category", "unknown"))] += 1
            severity_counts[str(v.get("severity", "unknown"))] += 1

    latencies_sorted = sorted(latencies)
    avg_latency = round(sum(latencies_sorted) / len(latencies_sorted), 2) if latencies_sorted else 0.0
    p95_idx = int(0.95 * (len(latencies_sorted) - 1)) if latencies_sorted else 0
    p95_latency = latencies_sorted[p95_idx] if latencies_sorted else 0

    return {
        "tenant_id": str(tenant_id),
        "total_calls": total_calls,
        "evaluated_calls": evaluated_calls,
        "failed_calls": failed_calls,
        "pending_calls": pending_calls,
        "safe_calls": safe_calls,
        "unsafe_calls": unsafe_calls,
        "overall_violation_rate": violation_rate,
        "violation_by_category": dict(category_counts),
        "violation_by_severity": dict(severity_counts),
        "risk_distribution": dict(risk_counts),
        "avg_evaluation_latency_ms": avg_latency,
        "p95_evaluation_latency_ms": p95_latency,
    }


async def generate_summary_csv(session: Any, tenant_id: uuid.UUID) -> str:
    """Generate a CSV audit report of all evaluated calls for a tenant."""
    rows = (
        await session.execute(
            select(Call, Evaluation)
            .outerjoin(Evaluation, Evaluation.call_id == Call.id)
            .where(Call.tenant_id == tenant_id)
            .order_by(Call.created_at.desc())
        )
    ).all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "call_uuid",
            "external_call_id",
            "agent_id",
            "call_status",
            "evaluation_status",
            "risk_score",
            "risk_level",
            "violation_count",
            "completeness",
            "duration_ms",
            "evaluated_at",
        ]
    )
    for call, ev in rows:
        tags = call.tags or {}
        ai_meta = (ev.ai_augmentation or {}) if ev else {}
        writer.writerow(
            [
                str(call.id),
                tags.get("external_call_id", ""),
                str(call.agent_id),
                call.status.value,
                ev.status.value if ev else "pending",
                ai_meta.get("risk_score", ""),
                ai_meta.get("risk_level", ""),
                len(ev.violations) if ev else 0,
                ai_meta.get("evaluation_completeness", ""),
                ev.duration_ms if ev else "",
                ev.evaluated_at.isoformat() if ev and ev.evaluated_at else "",
            ]
        )
    return buf.getvalue()
