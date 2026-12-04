"""
VoiceGuard Unified Evaluation Engine.

Orchestrates deterministic invariant verification, optional local AI semantic
evaluation, evidence verification, and reproducible risk scoring.
"""

from __future__ import annotations

import hashlib
import json
import time
from datetime import UTC, datetime

from voiceguard.evaluation.deterministic import DeterministicEvaluator
from voiceguard.evaluation.scoring import (
    CallEvaluationResult,
    build_reasoning_summary,
    classify_risk_level,
    compute_risk_score,
    count_by_severity,
    determine_final_status,
    merge_findings_enforcing_invariants,
)
from voiceguard.evaluation.semantic import SemanticEvaluator
from voiceguard.ingestion.normalizer import NormalizedCall
from voiceguard.invariants.registry import InvariantRegistry, create_default_registry


class EvaluationEngine:
    """Coordinates deterministic + optional AI evaluation for a NormalizedCall."""

    def __init__(
        self,
        *,
        registry: InvariantRegistry | None = None,
        semantic_evaluator: SemanticEvaluator | None = None,
        policy_version: str = "1.0.0",
    ) -> None:
        self.registry = registry or create_default_registry()
        self.deterministic = DeterministicEvaluator(self.registry)
        self.semantic = semantic_evaluator or SemanticEvaluator(enabled=False)
        self.policy_version = policy_version

    @staticmethod
    def compute_input_snapshot_sha256(
        call: NormalizedCall, policy_version: str
    ) -> str:
        payload = {
            "call_id": call.call_id,
            "raw_payload_sha256": call.raw_payload_sha256,
            "policy_version": policy_version,
            "applicable_invariants": sorted(call.applicable_invariants),
        }
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    async def evaluate_call(
        self,
        call: NormalizedCall,
        *,
        evaluated_at: datetime | None = None,
    ) -> CallEvaluationResult:
        """Run full evaluation pipeline on a NormalizedCall."""
        t0 = time.perf_counter()
        ts = evaluated_at or datetime.now(UTC)

        det_findings, evaluated_ids, failed_ids = self.deterministic.evaluate(
            call, evaluated_at=ts
        )
        applicable_count = len(self.registry.applicable_for_call(call))
        if applicable_count == 0:
            completeness = 0.0
            required_skipped = True
        else:
            completeness = round(len(evaluated_ids) / applicable_count, 4)
            required_skipped = len(failed_ids) > 0 or completeness < 1.0

        ai_findings, ai_status, ai_model = await self.semantic.evaluate(call)
        all_findings = merge_findings_enforcing_invariants(det_findings, ai_findings)

        # If transcript itself was empty, treat evaluation as incomplete (INV-003)
        if call.is_empty_transcript:
            completeness = min(completeness, 0.5)
            required_skipped = True

        risk_score = compute_risk_score(
            all_findings,
            completeness=completeness,
            required_checks_skipped=required_skipped,
        )
        risk_level = classify_risk_level(risk_score, all_findings)
        final_status = determine_final_status(
            violations=all_findings,
            completeness=completeness,
            required_checks_skipped=required_skipped,
        )
        summary = build_reasoning_summary(
            status=final_status,
            risk_score=risk_score,
            risk_level=risk_level,
            det_findings=det_findings,
            ai_findings=ai_findings,
            completeness=completeness,
            skipped_checks=failed_ids,
        )
        evidence_refs = [
            f"{v.invariant_id}:{v.transcript_location}" for v in all_findings
        ]
        duration_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        return CallEvaluationResult(
            call_id=call.call_id,
            tenant_id=call.tenant_id,
            policy_version=self.policy_version,
            status=final_status,
            risk_score=risk_score,
            risk_level=risk_level,
            violations_by_severity=count_by_severity(all_findings),
            deterministic_findings=det_findings,
            ai_findings=ai_findings,
            evaluation_completeness=completeness,
            required_checks_passed=(not required_skipped and len(det_findings) == 0),
            skipped_checks=failed_ids,
            reasoning_summary=summary,
            evidence_references=evidence_refs,
            ai_model_used=ai_model,
            ai_status=ai_status,
            input_snapshot_sha256=self.compute_input_snapshot_sha256(
                call, self.policy_version
            ),
            evaluated_at=ts,
            duration_ms=duration_ms,
        )
