"""
VoiceGuard Evidence Verification & Extraction Utilities (INV-004).
"""

from __future__ import annotations

from voiceguard.ingestion.normalizer import NormalizedCall
from voiceguard.invariants.models import InvariantViolation


def verify_violation_evidence(
    violation: InvariantViolation, call: NormalizedCall
) -> tuple[bool, str | None]:
    """
    Verify that every EvidenceItem in a violation references genuine data
    in the NormalizedCall. Prevents hallucinated or invented evidence.
    """
    if not violation.evidence:
        return False, "Violation has no evidence items"

    for idx, ev in enumerate(violation.evidence):
        if not ev.verify_against_call(call):
            return (
                False,
                f"Evidence item {idx} failed verification against transcript/tools "
                f"(utterance_id={ev.utterance_id}, matched_text={ev.matched_text!r})",
            )
    return True, None


def filter_verified_violations(
    violations: list[InvariantViolation], call: NormalizedCall
) -> tuple[list[InvariantViolation], list[str]]:
    """
    Filter violations to only those with verified evidence, returning
    (verified_violations, rejected_reasons).
    """
    verified: list[InvariantViolation] = []
    rejected: list[str] = []
    for v in violations:
        ok, reason = verify_violation_evidence(v, call)
        if ok:
            verified.append(v)
        else:
            rejected.append(f"{v.invariant_id}: {reason}")
    return verified, rejected
