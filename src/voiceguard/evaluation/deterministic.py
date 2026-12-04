"""
VoiceGuard Deterministic Evaluation Runner (INV-008 Pure Function).
"""

from __future__ import annotations

from datetime import UTC, datetime

from voiceguard.evaluation.evidence import filter_verified_violations
from voiceguard.ingestion.normalizer import NormalizedCall
from voiceguard.invariants.models import InvariantViolation
from voiceguard.invariants.registry import InvariantRegistry, create_default_registry


class DeterministicEvaluator:
    """
    Executes registered deterministic invariant rules against a NormalizedCall.
    Pure in-memory evaluation with zero I/O or external side effects.
    """

    def __init__(self, registry: InvariantRegistry | None = None) -> None:
        self.registry = registry or create_default_registry()

    def evaluate(
        self,
        call: NormalizedCall,
        *,
        evaluated_at: datetime | None = None,
    ) -> tuple[list[InvariantViolation], list[str], list[str]]:
        """
        Evaluate all applicable enabled invariants.

        Returns:
            (verified_violations, evaluated_invariant_ids, skipped_or_failed_ids)
        """
        ts = evaluated_at or datetime.now(UTC)
        applicable = self.registry.applicable_for_call(call)
        raw_violations: list[InvariantViolation] = []
        evaluated_ids: list[str] = []
        failed_ids: list[str] = []

        for reg in applicable:
            try:
                found = reg.evaluator(call, reg.definition)
                for v in found:
                    raw_violations.append(v.model_copy(update={"evaluated_at": ts}))
                evaluated_ids.append(reg.definition.id)
            except Exception:
                failed_ids.append(reg.definition.id)

        verified, rejected = filter_verified_violations(raw_violations, call)
        if rejected:
            failed_ids.extend(rejected)

        return verified, evaluated_ids, failed_ids
