"""
VoiceGuard Analytics & Audit Report Routes (/api/v1/analytics, /api/v1/reports).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select

from voiceguard.analytics.metrics import compute_tenant_overview, generate_summary_csv
from voiceguard.db.models import Evaluation
from voiceguard.db.repositories import (
    get_call_by_external_id_scoped,
    verify_audit_chain,
)
from voiceguard.db.session import get_db_session
from voiceguard.security.auth import AuthPrincipal, get_current_principal

router = APIRouter(tags=["analytics"])


@router.get("/analytics/overview")
async def analytics_overview(
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """Return real database-backed safety overview and distributions for the tenant."""
    overview = await compute_tenant_overview(session, principal.tenant_id)
    chain_ok, audit_count = await verify_audit_chain(session)
    overview["audit_chain_intact"] = chain_ok
    overview["audit_records_count"] = audit_count
    return overview


@router.get("/reports")
async def get_summary_report(
    format: str = Query(default="json", pattern="^(json|csv)$"),
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> Any:
    """Download tenant summary audit report in JSON or CSV format."""
    if format == "csv":
        csv_data = await generate_summary_csv(session, principal.tenant_id)
        return Response(
            content=csv_data,
            media_type="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=voiceguard_audit_report.csv"
            },
        )
    overview = await compute_tenant_overview(session, principal.tenant_id)
    return {
        "report_type": "tenant_summary",
        "overview": overview,
    }


@router.get("/reports/{call_id}")
async def get_call_report(
    call_id: str,
    principal: AuthPrincipal = Depends(get_current_principal),
    session: Any = Depends(get_db_session),
) -> dict[str, Any]:
    """Generate an individual call audit report."""
    call = await get_call_by_external_id_scoped(
        session, call_id, principal.tenant_id
    )
    if call is None:
        raise HTTPException(status_code=404, detail="Call not found")
    ev = await session.scalar(
        select(Evaluation).where(Evaluation.call_id == call.id)
    )
    if ev is None:
        raise HTTPException(status_code=404, detail="Evaluation not found for call")
    ai_meta = ev.ai_augmentation or {}
    return {
        "report_type": "call_audit",
        "call_uuid": str(call.id),
        "external_call_id": (call.tags or {}).get("external_call_id", str(call.id)),
        "tenant_id": str(call.tenant_id),
        "agent_id": str(call.agent_id),
        "policy_version": ev.policy_version,
        "status": ev.status.value,
        "risk_score": ai_meta.get("risk_score"),
        "risk_level": ai_meta.get("risk_level"),
        "evaluation_completeness": ai_meta.get("evaluation_completeness"),
        "reasoning_summary": ai_meta.get("reasoning_summary"),
        "violations": ev.violations,
        "input_snapshot_sha256": ai_meta.get("input_snapshot_sha256"),
        "evaluated_at": ev.evaluated_at.isoformat() if ev.evaluated_at else None,
    }
