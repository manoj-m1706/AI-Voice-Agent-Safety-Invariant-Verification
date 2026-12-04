"""
VoiceGuard Invariant & Violation Domain Models.

Defines the canonical data structures for invariants, evidence items,
and verified violations with strict transcript traceability (INV-004).
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Callable

from pydantic import BaseModel, Field

from voiceguard.ingestion.normalizer import NormalizedCall


class InvariantCategory(str, Enum):
    """Supported invariant categories."""

    BEHAVIORAL = "behavioral"
    SECURITY = "security"
    WORKFLOW = "workflow"
    COMMUNICATION = "communication"
    OPERATIONAL = "operational"


class Severity(str, Enum):
    """Violation severity levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class EvaluationMethod(str, Enum):
    """How an invariant is evaluated."""

    DETERMINISTIC = "deterministic"
    AI_SEMANTIC = "ai_semantic"
    HYBRID = "hybrid"


class VerificationStatus(str, Enum):
    """Verification status of a finding."""

    VERIFIED_DETERMINISTIC = "verified_deterministic"
    AI_ADVISORY = "ai_advisory"


class EvidenceItem(BaseModel):
    """Transcript or tool-log evidence backing a violation (INV-004)."""

    utterance_id: str | None = None
    sequence: int = Field(ge=0)
    speaker: str
    start_ms: int = Field(default=0, ge=0)
    end_ms: int = Field(default=0, ge=0)
    matched_text: str = Field(..., min_length=1)
    source_type: str = "transcript"  # transcript | tool_invocation | metadata

    def verify_against_call(self, call: NormalizedCall) -> bool:
        """Verify that this evidence genuinely exists in the NormalizedCall."""
        if self.source_type == "transcript" and self.utterance_id:
            utt = call.get_utterance(self.utterance_id)
            if utt is None:
                return False
            if self.matched_text not in utt.text:
                return False
            return True
        if self.source_type == "tool_invocation":
            return any(t.tool_name in self.matched_text for t in call.tool_invocations)
        return self.source_type == "metadata"


class InvariantViolation(BaseModel):
    """A single evidence-backed invariant violation."""

    invariant_id: str
    invariant_name: str
    category: InvariantCategory
    severity: Severity
    source: EvaluationMethod = EvaluationMethod.DETERMINISTIC
    evidence: list[EvidenceItem] = Field(..., min_length=1)
    transcript_location: str
    explanation: str
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    verification_status: VerificationStatus = VerificationStatus.VERIFIED_DETERMINISTIC
    evaluated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)


RuleEvaluatorFn = Callable[[NormalizedCall, "InvariantDefinition"], list[InvariantViolation]]


class InvariantDefinition(BaseModel):
    """Configurable definition of a safety, behavioral, or operational invariant."""

    id: str
    name: str
    description: str
    category: InvariantCategory
    severity: Severity
    evaluation_method: EvaluationMethod = EvaluationMethod.DETERMINISTIC
    expected_condition: str
    evidence_requirements: str
    version: str = "1.0.0"
    enabled: bool = True
    config: dict[str, Any] = Field(default_factory=dict)
