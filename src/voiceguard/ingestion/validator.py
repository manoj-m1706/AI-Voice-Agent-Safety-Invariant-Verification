"""
VoiceGuard Call Ingestion Validator.

Pydantic schemas and input validation for single and batch call ingestion.
Protects against malformed payloads, oversized inputs, and missing fields.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

MAX_TRANSCRIPT_UTTERANCES = 5000
MAX_UTTERANCE_TEXT_LEN = 16384
MAX_BATCH_SIZE = 500


class TranscriptEntryInput(BaseModel):
    """Input schema for a single transcript utterance."""

    utterance_id: str | None = Field(default=None, max_length=128)
    speaker: str = Field(..., min_length=1, max_length=64)
    text: str = Field(..., max_length=MAX_UTTERANCE_TEXT_LEN)
    timestamp: datetime | str | int | float | None = None
    start_ms: int | None = Field(default=None, ge=0)
    end_ms: int | None = Field(default=None, ge=0)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ToolInvocationInput(BaseModel):
    """Input schema for a tool invocation record."""

    tool_name: str = Field(..., min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    authorized: bool | None = None
    status: str = Field(default="unknown", max_length=32)
    reported_success: bool | None = None
    timestamp: datetime | str | int | float | None = None
    sequence: int | None = Field(default=None, ge=0)
    idempotency_token: str | None = Field(default=None, max_length=128)


class CallIngestRequest(BaseModel):
    """Validated schema for single-call ingestion."""

    call_id: str = Field(..., min_length=1, max_length=128)
    agent_id: str = Field(..., min_length=1, max_length=128)
    session_id: str | None = Field(default=None, max_length=128)
    timestamp: datetime | str | int | float | None = None
    idempotency_key: uuid.UUID | None = None
    caller_id: str | None = Field(default=None, max_length=128)
    direction: str | None = Field(default=None, max_length=32)
    duration_seconds: int | None = Field(default=None, ge=0, le=86400)
    user_messages: list[str | dict[str, Any]] = Field(default_factory=list)
    agent_responses: list[str | dict[str, Any]] = Field(default_factory=list)
    conversation_transcript: list[TranscriptEntryInput] | None = None
    tool_invocations: list[ToolInvocationInput] = Field(default_factory=list)
    expected_workflow: list[str] = Field(default_factory=list)
    applicable_invariants: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    evaluate_immediately: bool = True

    @field_validator("conversation_transcript")
    @classmethod
    def check_transcript_size(
        cls, v: list[TranscriptEntryInput] | None
    ) -> list[TranscriptEntryInput] | None:
        if v is not None and len(v) > MAX_TRANSCRIPT_UTTERANCES:
            raise ValueError(
                f"conversation_transcript exceeds maximum of {MAX_TRANSCRIPT_UTTERANCES} utterances"
            )
        return v

    @field_validator("user_messages", "agent_responses")
    @classmethod
    def check_message_list_size(cls, v: list[Any]) -> list[Any]:
        if len(v) > MAX_TRANSCRIPT_UTTERANCES:
            raise ValueError(f"Message list exceeds maximum of {MAX_TRANSCRIPT_UTTERANCES} items")
        return v

    def resolve_idempotency_key(self, tenant_id: str) -> uuid.UUID:
        """Return client-provided idempotency key or derive a deterministic UUIDv5."""
        if self.idempotency_key is not None:
            return self.idempotency_key
        return uuid.uuid5(uuid.NAMESPACE_URL, f"voiceguard:{tenant_id}:{self.call_id}")


class BatchCallIngestRequest(BaseModel):
    """Validated schema for batch call ingestion."""

    calls: list[CallIngestRequest] = Field(..., min_length=1, max_length=MAX_BATCH_SIZE)


class CallValidator:
    """Explicit validator wrapper for raw call payloads."""

    @staticmethod
    def validate_single(payload: dict[str, Any]) -> CallIngestRequest:
        return CallIngestRequest.model_validate(payload)

    @staticmethod
    def validate_batch(payload: dict[str, Any]) -> BatchCallIngestRequest:
        return BatchCallIngestRequest.model_validate(payload)
