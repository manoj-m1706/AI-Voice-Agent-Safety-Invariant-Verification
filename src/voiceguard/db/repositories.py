"""
VoiceGuard Database Repositories & Hash-Chained Audit Trail.

Enforces:
- INV-001: Idempotent call & evaluation persistence
- INV-005: Tenant-scoped queries (strict tenant isolation)
- INV-006: Append-only SHA-256 hash-chained AuditLog
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.exc import IntegrityError

from voiceguard.core.exceptions import DuplicateCallError
from voiceguard.db.models import (
    AuditLog,
    Call,
    CallEvent,
    CallStatus,
    Evaluation,
    EvaluationStatus,
    Policy,
    Tenant,
)
from voiceguard.evaluation.scoring import CallEvaluationResult, FinalSafetyStatus
from voiceguard.ingestion.normalizer import NormalizedCall

GENESIS_HASH = b"\x00" * 32


def _compute_audit_row_hash(
    *,
    prev_hash: bytes,
    evaluation_id: uuid.UUID,
    call_id: uuid.UUID,
    tenant_id: uuid.UUID,
    policy_version: str,
    status: str,
    violations_json: dict[str, Any],
    invariants_passed: bool,
) -> bytes:
    payload = json.dumps(
        {
            "evaluation_id": str(evaluation_id),
            "call_id": str(call_id),
            "tenant_id": str(tenant_id),
            "policy_version": policy_version,
            "status": status,
            "violations_json": violations_json,
            "invariants_passed": invariants_passed,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(prev_hash + payload).digest()


async def ensure_tenant(
    session: Any,
    tenant_id: uuid.UUID,
    *,
    name: str = "Default Tenant",
    slug: str | None = None,
) -> Tenant:
    """Get or create a tenant record."""
    existing = await session.scalar(select(Tenant).where(Tenant.id == tenant_id))
    if existing is not None:
        return existing
    tenant = Tenant(
        id=tenant_id,
        name=name,
        slug=slug or f"tenant-{str(tenant_id)[:8]}",
        is_active=True,
    )
    session.add(tenant)
    await session.flush()
    return tenant


async def ensure_default_policy(
    session: Any,
    tenant_id: uuid.UUID,
    *,
    version: str = "1.0.0",
) -> Policy:
    """Get or create the active policy record for a tenant."""
    existing = await session.scalar(
        select(Policy).where(Policy.tenant_id == tenant_id, Policy.version == version)
    )
    if existing is not None:
        return existing
    policy = Policy(
        tenant_id=tenant_id,
        version=version,
        name="VoiceGuard Standard Safety Policy",
        description="Built-in deterministic safety, security, workflow, and operational invariants.",
        rules={"engine": "deterministic+optional_ai", "version": version},
        is_active=True,
    )
    session.add(policy)
    await session.flush()
    return policy


async def get_call_by_idempotency_key(
    session: Any, idempotency_key: uuid.UUID
) -> Call | None:
    return await session.scalar(
        select(Call).where(Call.idempotency_key == idempotency_key)
    )


async def get_call_scoped(
    session: Any, call_id: uuid.UUID, tenant_id: uuid.UUID
) -> Call | None:
    """Fetch a Call strictly scoped to tenant_id (INV-005)."""
    return await session.scalar(
        select(Call).where(Call.id == call_id, Call.tenant_id == tenant_id)
    )


async def get_call_by_external_id_scoped(
    session: Any, external_call_id: str, tenant_id: uuid.UUID
) -> Call | None:
    """Fetch a Call by external call_id string or UUID, scoped to tenant_id."""
    try:
        parsed_uuid = uuid.UUID(external_call_id)
        by_uuid = await get_call_scoped(session, parsed_uuid, tenant_id)
        if by_uuid is not None:
            return by_uuid
    except ValueError:
        pass
    # Fallback: match deterministic idempotency key derived from (tenant_id, external_call_id)
    derived_key = uuid.uuid5(
        uuid.NAMESPACE_URL, f"voiceguard:{tenant_id}:{external_call_id}"
    )
    return await session.scalar(
        select(Call).where(
            Call.idempotency_key == derived_key, Call.tenant_id == tenant_id
        )
    )


async def list_calls_scoped(
    session: Any,
    tenant_id: uuid.UUID,
    *,
    status: CallStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Call], int]:
    """List calls for a tenant with pagination."""
    base = select(Call).where(Call.tenant_id == tenant_id)
    count_q = select(func.count()).select_from(Call).where(Call.tenant_id == tenant_id)
    if status is not None:
        base = base.where(Call.status == status)
        count_q = count_q.where(Call.status == status)

    total = int((await session.scalar(count_q)) or 0)
    rows = (
        await session.execute(
            base.order_by(desc(Call.created_at)).limit(limit).offset(offset)
        )
    ).scalars().all()
    return list(rows), total


async def create_call_with_events(
    session: Any,
    normalized: NormalizedCall,
    *,
    tenant_uuid: uuid.UUID,
    idempotency_key: uuid.UUID,
    caller_id: str | None = None,
    direction: str | None = None,
    duration_seconds: int | None = None,
) -> Call:
    """Persist a NormalizedCall and its CallEvents atomically."""
    agent_uuid = _coerce_uuid(normalized.agent_id)
    call_uuid = uuid.uuid4()

    call = Call(
        id=call_uuid,
        tenant_id=tenant_uuid,
        agent_id=agent_uuid,
        caller_id=caller_id,
        idempotency_key=idempotency_key,
        status=CallStatus.QUEUED,
        audio_format="json_transcript",
        audio_size_bytes=len(json.dumps(normalized.raw_payload, default=str).encode("utf-8")),
        audio_sha256=normalized.raw_payload_sha256,
        audio_object_key=f"tenants/{tenant_uuid}/calls/{call_uuid}/payload.json",
        duration_seconds=duration_seconds,
        direction=direction,
        started_at=normalized.timestamp,
        tags={
            "external_call_id": normalized.call_id,
            "session_id": normalized.session_id,
            "expected_workflow": normalized.expected_workflow,
            "applicable_invariants": normalized.applicable_invariants,
            "metadata": normalized.metadata,
            "normalization_warnings": normalized.normalization_warnings,
        },
    )
    session.add(call)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        existing = await get_call_by_idempotency_key(session, idempotency_key)
        raise DuplicateCallError(
            "Duplicate idempotency_key",
            existing_call_id=str(existing.id) if existing else None,
        ) from exc

    # Store normalized utterances + tool invocations + raw snapshot as CallEvents
    events: list[CallEvent] = []
    for utt in normalized.utterances:
        events.append(
            CallEvent(
                call_id=call.id,
                event_type="transcription",
                sequence=utt.sequence,
                payload=utt.model_dump(mode="json"),
                event_idempotency_key=uuid.uuid5(
                    uuid.NAMESPACE_OID, f"{call.id}:utt:{utt.sequence}"
                ),
            )
        )
    for idx, tool in enumerate(normalized.tool_invocations):
        events.append(
            CallEvent(
                call_id=call.id,
                event_type="tool_invocation",
                sequence=100_000 + idx,
                payload=tool.model_dump(mode="json"),
                event_idempotency_key=uuid.uuid5(
                    uuid.NAMESPACE_OID, f"{call.id}:tool:{idx}"
                ),
            )
        )
    events.append(
        CallEvent(
            call_id=call.id,
            event_type="normalized_call",
            sequence=999_999,
            payload=normalized.model_dump(mode="json", exclude={"raw_payload"}),
            event_idempotency_key=uuid.uuid5(uuid.NAMESPACE_OID, f"{call.id}:norm"),
        )
    )
    session.add_all(events)
    await session.flush()
    return call


async def load_normalized_call(session: Any, call_id: uuid.UUID) -> NormalizedCall | None:
    """Reconstruct NormalizedCall from persisted CallEvent."""
    ev = await session.scalar(
        select(CallEvent).where(
            CallEvent.call_id == call_id,
            CallEvent.event_type == "normalized_call",
        )
    )
    if ev is None:
        return None
    return NormalizedCall.model_validate(ev.payload)


def _map_eval_status(status: FinalSafetyStatus) -> EvaluationStatus:
    return {
        FinalSafetyStatus.SAFE: EvaluationStatus.SAFE,
        FinalSafetyStatus.VIOLATION: EvaluationStatus.VIOLATION,
        FinalSafetyStatus.INCOMPLETE: EvaluationStatus.INCOMPLETE,
        FinalSafetyStatus.ERROR: EvaluationStatus.ERROR,
    }[status]


async def save_evaluation_and_audit(
    session: Any,
    *,
    call: Call,
    policy: Policy,
    result: CallEvaluationResult,
) -> Evaluation:
    """
    Persist Evaluation (idempotently, INV-001) and append hash-chained AuditLog (INV-006).
    """
    existing = await session.scalar(
        select(Evaluation).where(Evaluation.call_id == call.id)
    )
    serialized_det = [v.model_dump(mode="json") for v in result.deterministic_findings]
    serialized_ai = [v.model_dump(mode="json") for v in result.ai_findings]
    all_violations = serialized_det + serialized_ai

    eval_status = _map_eval_status(result.status)
    ai_meta = {
        "ai_status": result.ai_status,
        "ai_model_used": result.ai_model_used,
        "ai_findings_count": len(serialized_ai),
        "risk_score": result.risk_score,
        "risk_level": result.risk_level.value,
        "evaluation_completeness": result.evaluation_completeness,
        "violations_by_severity": result.violations_by_severity,
        "reasoning_summary": result.reasoning_summary,
        "evidence_references": result.evidence_references,
        "input_snapshot_sha256": result.input_snapshot_sha256,
    }

    if existing is None:
        evaluation = Evaluation(
            id=uuid.uuid4(),
            call_id=call.id,
            policy_id=policy.id,
            status=eval_status,
            policy_version=result.policy_version,
            violations=all_violations,
            invariants_passed=result.required_checks_passed,
            invariant_failures=[
                {"skipped_check": s} for s in result.skipped_checks
            ],
            ai_augmentation=ai_meta,
            evaluated_at=result.evaluated_at,
            duration_ms=int(round(result.duration_ms)),
        )
        session.add(evaluation)
        await session.flush()
    else:
        evaluation = existing

    # Update Call status & summary tags
    call.status = (
        CallStatus.FAILED
        if result.status == FinalSafetyStatus.ERROR
        else CallStatus.COMPLETED
    )
    call.completed_at = datetime.now(UTC)
    updated_tags = dict(call.tags or {})
    updated_tags["evaluation_summary"] = {
        "status": result.status.value,
        "risk_score": result.risk_score,
        "risk_level": result.risk_level.value,
        "violation_count": len(all_violations),
        "completeness": result.evaluation_completeness,
    }
    call.tags = updated_tags

    # Append hash-chained AuditLog entry (INV-006)
    last_audit = await session.scalar(
        select(AuditLog).order_by(desc(AuditLog.id)).limit(1)
    )
    prev_hash = last_audit.row_hash if last_audit is not None else GENESIS_HASH
    violations_payload = {
        "violations": all_violations,
        "risk_score": result.risk_score,
        "risk_level": result.risk_level.value,
        "input_snapshot_sha256": result.input_snapshot_sha256,
    }
    row_hash = _compute_audit_row_hash(
        prev_hash=prev_hash,
        evaluation_id=evaluation.id,
        call_id=call.id,
        tenant_id=call.tenant_id,
        policy_version=result.policy_version,
        status=result.status.value,
        violations_json=violations_payload,
        invariants_passed=result.required_checks_passed,
    )
    audit_entry = AuditLog(
        evaluation_id=evaluation.id,
        call_id=call.id,
        tenant_id=call.tenant_id,
        policy_version=result.policy_version,
        status=result.status.value,
        violations_json=violations_payload,
        invariants_passed=result.required_checks_passed,
        prev_hash=prev_hash,
        row_hash=row_hash,
    )
    session.add(audit_entry)
    await session.flush()
    return evaluation


async def verify_audit_chain(session: Any) -> tuple[bool, int]:
    """Verify SHA-256 hash chain integrity across all AuditLog rows."""
    rows = (
        await session.execute(select(AuditLog).order_by(AuditLog.id.asc()))
    ).scalars().all()
    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return False, len(rows)
        recomputed = _compute_audit_row_hash(
            prev_hash=row.prev_hash,
            evaluation_id=row.evaluation_id,
            call_id=row.call_id,
            tenant_id=row.tenant_id,
            policy_version=row.policy_version,
            status=row.status,
            violations_json=row.violations_json,
            invariants_passed=row.invariants_passed,
        )
        if row.row_hash != recomputed:
            return False, len(rows)
        expected_prev = row.row_hash
    return True, len(rows)


def _coerce_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        return uuid.uuid5(uuid.NAMESPACE_OID, value)
