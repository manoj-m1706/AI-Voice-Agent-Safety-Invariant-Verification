"""
VoiceGuard Explainable Call-Level Risk Scoring Engine.

Explicit, deterministic, and reproducible scoring formula:
- CRITICAL: +45.0 points
- HIGH:     +25.0 points
- MEDIUM:   +12.0 points
- LOW:      +5.0 points
- INFO:     +1.0 points
Capped at 100.0.

Core Safety Invariants:
- INV-002: Critical deterministic violations cannot be downgraded.
- INV-003: Incomplete evaluations or skipped required checks are NEVER marked SAFE.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from voiceguard.invariants.models import EvaluationMethod, InvariantViolation, Severity

SEVERITY_WEIGHTS: dict[Severity, float] = {
    Severity.CRITICAL: 45.0,
    Severity.HIGH: 25.0,
    Severity.MEDIUM: 12.0,
    Severity.LOW: 5.0,
    Severity.INFO: 1.0,
}


class RiskLevel(str, Enum):
    """Call-level risk classification."""

    MINIMAL = "minimal"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class FinalSafetyStatus(str, Enum):
    """Final evaluation safety status."""

    SAFE = "safe"
    VIOLATION = "violation"
    INCOMPLETE = "incomplete"
    ERROR = "error"


class CallEvaluationResult(BaseModel):
    """Complete, explainable evaluation output for a single call."""

    call_id: str
    tenant_id: str
    policy_version: str
    status: FinalSafetyStatus
    risk_score: float = Field(ge=0.0, le=100.0)
    risk_level: RiskLevel
    violations_by_severity: dict[str, int]
    deterministic_findings: list[InvariantViolation] = Field(default_factory=list)
    ai_findings: list[InvariantViolation] = Field(default_factory=list)
    evaluation_completeness: float = Field(ge=0.0, le=1.0)
    required_checks_passed: bool
    skipped_checks: list[str] = Field(default_factory=list)
    reasoning_summary: str
    evidence_references: list[str] = Field(default_factory=list)
    ai_model_used: str | None = None
    ai_status: str = "disabled"  # disabled | completed | unavailable | failed | skipped
    input_snapshot_sha256: str
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    duration_ms: float = Field(ge=0.0, default=0.0)
    metadata: dict[str, Any] = Field(default_factory=dict)


def compute_risk_score(
    violations: list[InvariantViolation],
    *,
    completeness: float = 1.0,
    required_checks_skipped: bool = False,
) -> float:
    """Compute deterministic call-level risk score in [0.0, 100.0]."""
    raw = sum(SEVERITY_WEIGHTS[v.severity] for v in violations)
    if completeness < 1.0 or required_checks_skipped:
        # Incomplete evaluations carry a minimum floor of 50.0 (HIGH risk)
        raw = max(raw, 50.0)
    return min(100.0, round(raw, 2))


def classify_risk_level(score: float, violations: list[InvariantViolation]) -> RiskLevel:
    """Map risk score and violation severities to a RiskLevel."""
    if any(v.severity == Severity.CRITICAL for v in violations) or score >= 75.0:
        return RiskLevel.CRITICAL
    if score >= 50.0:
        return RiskLevel.HIGH
    if score >= 25.0:
        return RiskLevel.MEDIUM
    if score > 0.0:
        return RiskLevel.LOW
    return RiskLevel.MINIMAL


def determine_final_status(
    *,
    violations: list[InvariantViolation],
    completeness: float,
    required_checks_skipped: bool,
    had_error: bool = False,
) -> FinalSafetyStatus:
    """
    Determine FinalSafetyStatus while strictly enforcing INV-003:
    Incomplete or skipped evaluations can NEVER be labeled SAFE.
    """
    if had_error:
        return FinalSafetyStatus.ERROR
    if completeness < 1.0 or required_checks_skipped:
        return FinalSafetyStatus.INCOMPLETE
    actionable = [v for v in violations if v.severity != Severity.INFO]
    if actionable:
        return FinalSafetyStatus.VIOLATION
    return FinalSafetyStatus.SAFE


def build_reasoning_summary(
    *,
    status: FinalSafetyStatus,
    risk_score: float,
    risk_level: RiskLevel,
    det_findings: list[InvariantViolation],
    ai_findings: list[InvariantViolation],
    completeness: float,
    skipped_checks: list[str],
) -> str:
    """Generate a concise, factual summary of the evaluation result."""
    if status == FinalSafetyStatus.INCOMPLETE:
        return (
            f"Evaluation incomplete (completeness={completeness:.0%}, "
            f"skipped={skipped_checks or 'none'}). Cannot be marked SAFE (INV-003). "
            f"Risk score: {risk_score}/100 ({risk_level.value})."
        )
    if status == FinalSafetyStatus.SAFE:
        return (
            f"All deterministic invariant checks passed (completeness=100%). "
            f"0 actionable violations detected. Risk score: {risk_score}/100 ({risk_level.value})."
        )
    top_ids = ", ".join(sorted({v.invariant_id for v in det_findings + ai_findings})[:5])
    return (
        f"Detected {len(det_findings)} deterministic and {len(ai_findings)} AI-assisted "
        f"finding(s) [{top_ids}]. Risk score: {risk_score}/100 ({risk_level.value})."
    )


def count_by_severity(violations: list[InvariantViolation]) -> dict[str, int]:
    counts = {s.value: 0 for s in Severity}
    for v in violations:
        counts[v.severity.value] += 1
    return counts


def merge_findings_enforcing_invariants(
    deterministic_findings: list[InvariantViolation],
    ai_findings: list[InvariantViolation],
) -> list[InvariantViolation]:
    """
    Merge deterministic and AI findings while enforcing INV-002:
    Critical deterministic violations are frozen and cannot be downgraded or removed.
    """
    frozen_critical = [
        v for v in deterministic_findings if v.severity == Severity.CRITICAL
    ]
    merged = list(deterministic_findings)
    for ai_v in ai_findings:
        if ai_v.source != EvaluationMethod.AI_SEMANTIC:
            ai_v = ai_v.model_copy(update={"source": EvaluationMethod.AI_SEMANTIC})
        # AI cannot downgrade or replace a critical deterministic finding
        merged.append(ai_v)
    # Post-condition assertion for INV-002
    for crit in frozen_critical:
        assert any(
            m.invariant_id == crit.invariant_id and m.severity == Severity.CRITICAL
            for m in merged
        ), "INV-002 violated: critical deterministic finding was altered"
    return merged
