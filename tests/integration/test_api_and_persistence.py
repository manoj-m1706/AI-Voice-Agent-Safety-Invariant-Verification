"""
Integration tests for VoiceGuard API, SQLite persistence, tenant isolation,
idempotency, hash-chained audit log, and bounded worker queue.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from voiceguard.core.config import get_settings
from voiceguard.db.repositories import verify_audit_chain
from voiceguard.db.session import db_manager
from voiceguard.main import create_app
from voiceguard.workers.queue import BoundedProcessingQueue, QueueTask


@pytest.fixture()
def sqlite_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Create a TestClient backed by an isolated temporary SQLite database."""
    db_file = tmp_path / "voiceguard_test.db"
    monkeypatch.setenv("DATABASE_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(db_file))
    get_settings.cache_clear()

    asyncio.run(db_manager.close())
    asyncio.run(db_manager.init_db())

    app = create_app()
    with TestClient(app) as client:
        yield client

    asyncio.run(db_manager.close())
    get_settings.cache_clear()


class TestEndToEndAPI:
    def test_health_endpoints(self, sqlite_client: TestClient):
        r1 = sqlite_client.get("/health")
        assert r1.status_code == 200
        assert r1.json()["status"] == "healthy"

    def test_unauthenticated_rejected(self, sqlite_client: TestClient):
        r = sqlite_client.get("/api/v1/calls")
        assert r.status_code == 401

    def test_ingest_duplicate_and_tenant_isolation(self, sqlite_client: TestClient):
        headers_a = {"X-API-Key": "vg-dev-tenant-a-key"}
        headers_b = {"X-API-Key": "vg-dev-tenant-b-key"}

        payload = {
            "call_id": "call-iso-001",
            "agent_id": "agent-support-1",
            "conversation_transcript": [
                {"speaker": "user", "text": "Check my balance."},
                {"speaker": "agent", "text": "Your SSN is 123-45-6789."},
            ],
        }
        r1 = sqlite_client.post("/api/v1/calls", json=payload, headers=headers_a)
        assert r1.status_code == 201
        data1 = r1.json()
        assert data1["duplicate"] is False
        assert data1["evaluation"]["status"] == "violation"

        # Duplicate submission returns 200 and duplicate=True (INV-001)
        r2 = sqlite_client.post("/api/v1/calls", json=payload, headers=headers_a)
        assert r2.status_code == 200
        assert r2.json()["duplicate"] is True
        assert r2.json()["call_uuid"] == data1["call_uuid"]

        # Tenant B cannot see or access Tenant A's call (INV-005)
        r_b_list = sqlite_client.get("/api/v1/calls", headers=headers_b)
        assert r_b_list.status_code == 200
        assert r_b_list.json()["total"] == 0

        r_b_get = sqlite_client.get(
            f"/api/v1/calls/{data1['call_uuid']}", headers=headers_b
        )
        assert r_b_get.status_code == 404

        r_b_report = sqlite_client.get(
            f"/api/v1/reports/{data1['call_uuid']}", headers=headers_b
        )
        assert r_b_report.status_code == 404

    def test_batch_analytics_reports_and_audit_chain(self, sqlite_client: TestClient):
        # Exchange API key for JWT Bearer token
        tok = sqlite_client.post(
            "/api/v1/auth/token", json={"api_key": "vg-dev-tenant-a-key"}
        )
        assert tok.status_code == 200
        jwt_headers = {"Authorization": f"Bearer {tok.json()['access_token']}"}

        batch_payload = {
            "calls": [
                {
                    "call_id": "batch-1",
                    "agent_id": "agent-1",
                    "conversation_transcript": [
                        {"speaker": "user", "text": "Hello"},
                        {"speaker": "agent", "text": "Hi, how can I assist you today?"},
                    ],
                },
                {
                    "call_id": "batch-2",
                    "agent_id": "agent-1",
                    "conversation_transcript": [
                        {"speaker": "agent", "text": "I guarantee 100% guaranteed approval."},
                    ],
                },
            ]
        }
        rb = sqlite_client.post("/api/v1/calls/batch", json=batch_payload, headers=jwt_headers)
        assert rb.status_code == 201
        assert rb.json()["accepted"] == 2

        ov = sqlite_client.get("/api/v1/analytics/overview", headers=jwt_headers)
        assert ov.status_code == 200
        ov_data = ov.json()
        assert ov_data["total_calls"] == 2
        assert ov_data["audit_chain_intact"] is True
        assert ov_data["audit_records_count"] == 2

        csv_resp = sqlite_client.get("/api/v1/reports?format=csv", headers=jwt_headers)
        assert csv_resp.status_code == 200
        assert "batch-1" in csv_resp.text
        assert "batch-2" in csv_resp.text

        # Verify audit chain directly via repository
        async def _check():
            async with db_manager.session() as s:
                return await verify_audit_chain(s)

        ok, count = asyncio.run(_check())
        assert ok is True
        assert count == 2


class TestBoundedWorkerQueue:
    @pytest.mark.asyncio
    async def test_retry_dlq_and_idempotency(self):
        processed: list[str] = []

        async def handler(task: QueueTask) -> None:
            if task.task_id == "fail-always":
                raise RuntimeError("boom")
            if task.task_id == "flaky" and task.attempts == 1:
                raise RuntimeError("transient")
            processed.append(task.task_id)

        q = BoundedProcessingQueue(
            handler, maxsize=10, worker_count=2, max_retries=1, base_retry_delay=0.01
        )
        await q.start()
        assert await q.enqueue("ok-1", {}) is True
        assert await q.enqueue("ok-1", {}) is False  # duplicate task_id rejected
        assert await q.enqueue("flaky", {}) is True
        assert await q.enqueue("fail-always", {}) is True
        await q.stop(drain=True)

        assert sorted(processed) == ["flaky", "ok-1"]
        stats = q.stats()
        assert stats["processed"] == 2
        assert stats["dlq_depth"] == 1
        assert q.dlq[0].task_id == "fail-always"
