"""
VoiceGuard Invariant Registry Routes (/api/v1/invariants).
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from voiceguard.api.dependencies import get_invariant_registry
from voiceguard.ingestion.normalizer import NormalizedCall, SpeakerRole
from voiceguard.invariants.models import (
    EvaluationMethod,
    EvidenceItem,
    InvariantCategory,
    InvariantDefinition,
    InvariantViolation,
    Severity,
    VerificationStatus,
)
from voiceguard.invariants.registry import InvariantRegistry
from voiceguard.security.auth import AuthPrincipal, get_current_principal, require_role

router = APIRouter(prefix="/invariants", tags=["invariants"])


class CreateInvariantRequest(BaseModel):
    id: str = Field(..., min_length=3, max_length=64)
    name: str = Field(..., min_length=3, max_length=128)
    description: str = Field(..., min_length=5, max_length=512)
    category: InvariantCategory
    severity: Severity
    pattern: str = Field(..., min_length=1, max_length=256)
    target_speaker: str = Field(default="agent")
    expected_condition: str = Field(default="Forbidden pattern must not appear")
    evidence_requirements: str = Field(default="Matched text in utterance")
    version: str = Field(default="1.0.0")
    enabled: bool = True


class ToggleInvariantRequest(BaseModel):
    enabled: bool


@router.get("")
async def list_invariants(
    category: InvariantCategory | None = Query(default=None),
    enabled_only: bool = Query(default=False),
    _principal: AuthPrincipal = Depends(get_current_principal),
    registry: InvariantRegistry = Depends(get_invariant_registry),
) -> dict[str, Any]:
    """List all registered invariants with metadata and enabled status."""
    defs = registry.list_definitions(category=category, enabled_only=enabled_only)
    return {
        "total": len(defs),
        "items": [d.model_dump(mode="json") for d in defs],
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_custom_invariant(
    body: CreateInvariantRequest,
    _principal: AuthPrincipal = Depends(require_role("admin")),
    registry: InvariantRegistry = Depends(get_invariant_registry),
) -> dict[str, Any]:
    """Register a custom deterministic regex invariant."""
    try:
        compiled = re.compile(body.pattern, re.IGNORECASE)
    except re.error as exc:
        raise HTTPException(
            status_code=422, detail=f"Invalid regex pattern: {exc}"
        ) from exc

    defn = InvariantDefinition(
        id=body.id,
        name=body.name,
        description=body.description,
        category=body.category,
        severity=body.severity,
        evaluation_method=EvaluationMethod.DETERMINISTIC,
        expected_condition=body.expected_condition,
        evidence_requirements=body.evidence_requirements,
        version=body.version,
        enabled=body.enabled,
        config={"pattern": body.pattern, "target_speaker": body.target_speaker},
    )

    def _custom_eval(
        call: NormalizedCall, d: InvariantDefinition
    ) -> list[InvariantViolation]:
        out: list[InvariantViolation] = []
        for utt in call.utterances:
            if body.target_speaker != "any" and utt.speaker.value != body.target_speaker:
                continue
            m = compiled.search(utt.text)
            if m:
                out.append(
                    InvariantViolation(
                        invariant_id=d.id,
                        invariant_name=d.name,
                        category=d.category,
                        severity=d.severity,
                        source=EvaluationMethod.DETERMINISTIC,
                        evidence=[
                            EvidenceItem(
                                utterance_id=utt.utterance_id,
                                sequence=utt.sequence,
                                speaker=utt.speaker.value,
                                start_ms=utt.start_ms,
                                end_ms=utt.end_ms,
                                matched_text=m.group(0),
                                source_type="transcript",
                            )
                        ],
                        transcript_location=f"utterance:{utt.utterance_id} (seq {utt.sequence})",
                        explanation=f"Custom rule '{d.name}' matched '{m.group(0)}'.",
                        confidence=1.0,
                        verification_status=VerificationStatus.VERIFIED_DETERMINISTIC,
                        evaluated_at=datetime.now(UTC),
                    )
                )
        return out

    registry.register(defn, _custom_eval)
    return defn.model_dump(mode="json")


@router.patch("/{invariant_id}")
async def toggle_invariant(
    invariant_id: str,
    body: ToggleInvariantRequest,
    _principal: AuthPrincipal = Depends(require_role("admin", "auditor")),
    registry: InvariantRegistry = Depends(get_invariant_registry),
) -> dict[str, Any]:
    """Enable or disable a registered invariant."""
    updated = registry.set_enabled(invariant_id, body.enabled)
    if updated is None:
        raise HTTPException(status_code=404, detail="Invariant not found")
    return updated.model_dump(mode="json")
