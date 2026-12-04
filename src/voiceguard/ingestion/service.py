"""
VoiceGuard Call Ingestion Service.

Coordinates validation, transcript normalization, duplicate detection,
idempotent persistence, and evaluation dispatch.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from voiceguard.core.exceptions import DuplicateCallError
from voiceguard.core.logging import get_logger
from voiceguard.db.models import Call, CallStatus
from voiceguard.db.repositories import (
    create_call_with_events,
    ensure_default_policy,
    ensure_tenant,
    get_call_by_idempotency_key,
    save_evaluation_and_audit,
)
from voiceguard.evaluation.engine import EvaluationEngine
from voiceguard.evaluation.scoring import CallEvaluationResult
from voiceguard.ingestion.normalizer import NormalizedCall, TranscriptNormalizer
from voiceguard.ingestion.validator import CallIngestRequest

logger = get_logger(__name__)


@dataclass
class IngestOutcome:
    """Result of ingesting a single call."""

    call: Call
    normalized: NormalizedCall | None
    duplicate: bool
    evaluation: CallEvaluationResult | None = None


class IngestionService:
    """Idempotent, tenant-isolated call ingestion pipeline."""

    def __init__(
        self,
        *,
        normalizer: TranscriptNormalizer | None = None,
        evaluation_engine: EvaluationEngine | None = None,
    ) -> None:
        self.normalizer = normalizer or TranscriptNormalizer()
        self.evaluation_engine = evaluation_engine or EvaluationEngine()

    async def ingest_call(
        self,
        session: Any,
        request: CallIngestRequest,
        *,
        authenticated_tenant_id: uuid.UUID,
        evaluate_now: bool = True,
    ) -> IngestOutcome:
        """
        Ingest a single call for an authenticated tenant.

        Never trusts client-supplied tenant IDs; always uses authenticated_tenant_id.
        """
        tenant_str = str(authenticated_tenant_id)
        idempotency_key = request.resolve_idempotency_key(tenant_str)

        await ensure_tenant(session, authenticated_tenant_id)
        policy = await ensure_default_policy(session, authenticated_tenant_id)

        existing = await get_call_by_idempotency_key(session, idempotency_key)
        if existing is not None:
            return IngestOutcome(call=existing, normalized=None, duplicate=True)

        normalized = self.normalizer.normalize(
            request.model_dump(mode="json"),
            tenant_id=tenant_str,
        )

        try:
            call = await create_call_with_events(
                session,
                normalized,
                tenant_uuid=authenticated_tenant_id,
                idempotency_key=idempotency_key,
                caller_id=request.caller_id,
                direction=request.direction,
                duration_seconds=request.duration_seconds,
            )
        except DuplicateCallError:
            existing = await get_call_by_idempotency_key(session, idempotency_key)
            assert existing is not None
            return IngestOutcome(call=existing, normalized=None, duplicate=True)

        eval_result: CallEvaluationResult | None = None
        if evaluate_now and request.evaluate_immediately:
            call.status = CallStatus.PROCESSING
            eval_result = await self.evaluation_engine.evaluate_call(normalized)
            await save_evaluation_and_audit(
                session, call=call, policy=policy, result=eval_result
            )

        logger.info(
            "voiceguard.call.ingested",
            call_id=str(call.id),
            tenant_id=tenant_str,
            status=call.status.value,
        )
        return IngestOutcome(
            call=call,
            normalized=normalized,
            duplicate=False,
            evaluation=eval_result,
        )
