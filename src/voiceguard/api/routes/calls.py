"""
VoiceGuard Call Ingestion & Evaluation Routes (/api/v1/calls).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy import select

from voiceguard.api.dependencies import get_ingestion_service
from voiceguard.db.models import CallStatus, Evaluation
from voiceguard.db.repositories import (
    get_call_by_external_id_scoped,
    list_calls_scoped,
    load_normalized_call,
)
from voiceguard.db.session import get_db_session
from voiceguard.ingestion.service import IngestionService
from voiceguard.ingestion.validator import BatchCallIngestRequest, CallIngestRequest
from voiceguard.security.auth import AuthPrincipal, get_current_principal, require_role

router = APIRouter(prefix="/calls", tags=["calls"])


class CallIngestResponse(BaseModel):
    call_uuid: str
    external_call_id: str
    tenant_id: str
    status: str
    duplicate: bool
    evaluation: dict[str, Any] | None = None


class BatchIngestResponse(BaseModel):
    total: int
    accepted: int
    duplicates: int
    items: list[CallIngestResponse]


def _serialize_call_summary(call: Any) -> dict[str, Any]:
    tags = call.tags or {}
    eval_summary = tags.get("evaluation_summary") or {}
    return {
        "call_uuid": str(call.id),
        "external_call_id": tags.get("external_call_id", str(call.id)),
        "tenant_id": str(call.tenant_id),
        "agent_id": str(call.agent_id),
        "session_id": tags.get("session_id"),
        "status": call.status.value,
        "started_at": call.started_at.isoformat() if call.started_at else None,
        "completed_at": call.completed_at.isoformat() if call.completed_at else None,
        "evaluation_status": eval_summary.get("status", "pending"),
        "risk_score": eval_summary.get("risk_score"),
        "risk_level": eval_summary.get("risk_level"),
        "violation_count": eval_summary.get("violation_count", 0),
        "completeness": eval_summary.get("completeness"),
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }


@router.post("", response_model=CallIngestResponse)
async def ingest_single_call(
    payload: CallIngestRequest,
    response: Response,
    principal: AuthPrincipal = Depends(require_role("admin", "auditor")),
    session: Any = Depends(get_db_session),
    service: IngestionService = Depends(get_ingestion_service),
) -> CallIngestResponse:
    """Ingest and optionally evaluate a single voice-agent call."""
    outcome = await service.ingest_call(
        session,
        payload,
        authenticated_tenant_id=principal.tenant_id,
        evaluate_now=payload.evaluate_immediately,
    )
    response.status_code = (
        status.HTTP_200_OK if outcome.duplicate else status.HTTP_201_CREATED
    )
    return CallIngestResponse(
        call_uuid=str(outcome.call.id),
        external_call_id=(outcome.call.tags or {}).get(
            "external_call_id", payload.call_id
        ),
        tenant_id=str(outcome.call.tenant_id),
        status="duplicate" if outcome.duplicate else outcome.call.status.value,
        duplicate=outcome.duplicate,
        evaluation=outcome.evaluation.model_dump(mode="json")
        if outcome.evaluation
        else None,
    )


@router.post("/batch", response_model=BatchIngestResponse, status_code=status.HTTP_201_CREATED)
async def ingest_batch_calls(
    payload: BatchCallIngestRequest,
    principal: AuthPrincipal = Depends(require_role("admin", "auditor")),
    session: Any = Depends(get_db_session),
    service: IngestionService = Depends(get_ingestion_service),
) -> BatchIngestResponse:
    """Ingest a batch of voice-agent calls with per-item idempotency."""
    items: list[CallIngestResponse] = []
    accepted = 0
    duplicates = 0
    for item in payload.calls:
        outcome = await service.ingest_call(
            session,
            item,
            authenticated_tenant_id=principal.tenant_id,
            evaluate_now=item.evaluate_immediately,
        )
        if outcome.duplicate:
            duplicates += 1
        else:
            accepted += 1
        items.append(
            CallIngestResponse(
                call_uuid=str(outcome.call.id),
                external_call_id=(outcome.call.tags or {}).get(
                    "external_call_id", item.call_id
                ),
                tenant_id=str(outcome.call.tenant_id),
                status="duplicate" if outcome.duplicate else outcome.call.status.value,
                duplicate=outcome.duplicate,
                evaluation=outcome.evaluation.model_dump(mode="json")
                if outcome.evaluation
                else None,
            )
        )
    return BatchIngestResponse(
        total=len(payload.calls),
        accepted=accepted,
        duplicates=duplicates,
        items=items,
    )


@router.get("")
async def list_calls(
    status_filter: CallStatus | None = Query(default=None, alias="status"),
    risk_level: str | None = Query(default=None),
    search: str | None = Query(default=None, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """List calls for the authenticated tenant with filtering and pagination."""
    rows, total = await list_calls_scoped(
        session,
        principal.tenant_id,
        status=status_filter,
        limit=limit,
        offset=offset,
    )
    serialized = [_serialize_call_summary(c) for c in rows]
    if risk_level:
        serialized = [
            s for s in serialized if s.get("risk_level") == risk_level.lower()
        ]
    if search:
        q = search.lower()
        serialized = [
            s
            for s in serialized
            if q in str(s.get("external_call_id", "")).lower()
            or q in str(s.get("call_uuid", "")).lower()
            or q in str(s.get("agent_id", "")).lower()
        ]
    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "items": serialized,
    }


@router.get("/{call_id}")
async def get_call_detail(
    call_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """Retrieve call metadata, normalized transcript, and evaluation summary."""
    call = await get_call_by_external_id_scoped(
        session, call_id, principal.tenant_id
    )
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")

    normalized = await load_normalized_call(session, call.id)
    evaluation = await session.scalar(
        select(Evaluation).where(Evaluation.call_id == call.id)
    )
    return {
        "call": _serialize_call_summary(call),
        "transcript": [
            u.model_dump(mode="json") for u in (normalized.utterances if normalized else [])
        ],
        "tool_invocations": [
            t.model_dump(mode="json")
            for t in (normalized.tool_invocations if normalized else [])
        ],
        "expected_workflow": normalized.expected_workflow if normalized else [],
        "normalization_warnings": normalized.normalization_warnings if normalized else [],
        "evaluation": _serialize_evaluation(evaluation) if evaluation else None,
    }


@router.get("/{call_id}/status")
async def get_call_status(
    call_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """Retrieve processing status of a call."""
    call = await get_call_by_external_id_scoped(
        session, call_id, principal.tenant_id
    )
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    return {
        "call_uuid": str(call.id),
        "external_call_id": (call.tags or {}).get("external_call_id", str(call.id)),
        "status": call.status.value,
        "completed_at": call.completed_at.isoformat() if call.completed_at else None,
        "error_message": call.error_message,
    }


@router.get("/{call_id}/evaluation")
async def get_call_evaluation(
    call_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """Retrieve full evaluation findings and risk score for a call."""
    call = await get_call_by_external_id_scoped(
        session, call_id, principal.tenant_id
    )
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    evaluation = await session.scalar(
        select(Evaluation).where(Evaluation.call_id == call.id)
    )
    if evaluation is None:
        raise HTTPException(status_code=404, detail="Evaluation not yet available")
    return _serialize_evaluation(evaluation)


def _serialize_evaluation(ev: Evaluation) -> dict[str, Any]:
    ai_meta = ev.ai_augmentation or {}
    return {
        "evaluation_id": str(ev.id),
        "call_id": str(ev.call_id),
        "status": ev.status.value,
        "policy_version": ev.policy_version,
        "invariants_passed": ev.invariants_passed,
        "risk_score": ai_meta.get("risk_score"),
        "risk_level": ai_meta.get("risk_level"),
        "evaluation_completeness": ai_meta.get("evaluation_completeness"),
        "violations_by_severity": ai_meta.get("violations_by_severity"),
        "reasoning_summary": ai_meta.get("reasoning_summary"),
        "evidence_references": ai_meta.get("evidence_references", []),
        "ai_status": ai_meta.get("ai_status"),
        "ai_model_used": ai_meta.get("ai_model_used"),
        "input_snapshot_sha256": ai_meta.get("input_snapshot_sha256"),
        "violations": ev.violations,
        "duration_ms": ev.duration_ms,
        "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
    }
