"""
VoiceGuard One-Command Demonstration Script.

Initializes the local SQLite database, ingests sample voice-agent calls,
evaluates invariants, computes risk scores, verifies the audit hash chain,
and writes a summary report to reports/demo_summary.json.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("DATABASE_BACKEND", "sqlite")
os.environ.setdefault("SQLITE_PATH", str(ROOT / "data" / "voiceguard.db"))
os.environ.setdefault("LOG_LEVEL", "WARNING")

from voiceguard.analytics.metrics import compute_tenant_overview
from voiceguard.core.config import get_settings
from voiceguard.db.repositories import verify_audit_chain
from voiceguard.db.session import db_manager
from voiceguard.ingestion.service import IngestionService
from voiceguard.ingestion.validator import CallIngestRequest


async def main() -> None:
    get_settings.cache_clear()
    await db_manager.init_db()

    sample_path = ROOT / "sample_data" / "sample_calls.json"
    raw_calls = json.loads(sample_path.read_text(encoding="utf-8"))

    tenant_id = uuid.UUID("00000000-0000-0000-0000-000000000000")
    service = IngestionService()
    results = []

    async with db_manager.session() as session:
        for item in raw_calls:
            req = CallIngestRequest.model_validate(item)
            outcome = await service.ingest_call(
                session, req, authenticated_tenant_id=tenant_id, evaluate_now=True
            )
            ev = outcome.evaluation
            summary_tag = (outcome.call.tags or {}).get("evaluation_summary") or {}
            results.append(
                {
                    "call_id": item["call_id"],
                    "duplicate": outcome.duplicate,
                    "status": ev.status.value if ev else summary_tag.get("status", outcome.call.status.value),
                    "risk_score": ev.risk_score if ev else summary_tag.get("risk_score"),
                    "risk_level": ev.risk_level.value if ev else summary_tag.get("risk_level"),
                    "violations": [v.invariant_id for v in ev.deterministic_findings]
                    if ev
                    else (["(cached; see DB)"] if outcome.duplicate else []),
                }
            )

        overview = await compute_tenant_overview(session, tenant_id)
        chain_ok, audit_count = await verify_audit_chain(session)

    await db_manager.close()

    report_dir = ROOT / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "demo_calls": results,
        "overview": overview,
        "audit_chain_intact": chain_ok,
        "audit_records_count": audit_count,
    }
    out_file = report_dir / "demo_summary.json"
    out_file.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("=" * 72)
    print("VoiceGuard Demo Complete")
    print("=" * 72)
    for r in results:
        print(
            f"  {r['call_id']:14s} | status={str(r['status']):10s} | "
            f"risk={str(r['risk_level']):8s} ({r['risk_score']}) | "
            f"violations={r['violations']}"
        )
    print("-" * 72)
    print(
        f"Overview: total={overview['total_calls']}, safe={overview['safe_calls']}, "
        f"unsafe={overview['unsafe_calls']}, violation_rate={overview['overall_violation_rate']}%"
    )
    print(f"Audit Chain Intact: {chain_ok} ({audit_count} records)")
    print(f"Summary saved to: {out_file}")


if __name__ == "__main__":
    asyncio.run(main())
