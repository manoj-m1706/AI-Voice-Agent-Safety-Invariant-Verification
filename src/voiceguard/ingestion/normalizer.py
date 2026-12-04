"""
VoiceGuard Transcript Normalization Layer.

Transforms heterogeneous voice-agent call payloads into a standardized,
traceable internal representation while preserving original source data.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from voiceguard.core.exceptions import ValidationError


class SpeakerRole(str, Enum):
    """Standardized speaker roles."""

    AGENT = "agent"
    USER = "user"
    SYSTEM = "system"
    UNKNOWN = "unknown"


class NormalizedUtterance(BaseModel):
    """Standardized single utterance with full source traceability."""

    utterance_id: str
    sequence: int = Field(ge=0)
    speaker: SpeakerRole
    raw_speaker: str
    text: str
    timestamp: datetime | None = None
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    raw_data: dict[str, Any] = Field(default_factory=dict)


class ToolInvocation(BaseModel):
    """Standardized tool/action invocation record."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    authorized: bool | None = None
    status: str = "unknown"  # success | failed | denied | unknown
    reported_success: bool | None = None
    timestamp: datetime | None = None
    sequence: int | None = None
    idempotency_token: str | None = None
    raw_data: dict[str, Any] = Field(default_factory=dict)


class NormalizedCall(BaseModel):
    """Standardized internal representation of an ingested voice-agent call."""

    call_id: str
    tenant_id: str
    agent_id: str
    session_id: str
    timestamp: datetime
    utterances: list[NormalizedUtterance] = Field(default_factory=list)
    tool_invocations: list[ToolInvocation] = Field(default_factory=list)
    expected_workflow: list[str] = Field(default_factory=list)
    applicable_invariants: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    normalization_warnings: list[str] = Field(default_factory=list)
    raw_payload_sha256: str
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_empty_transcript(self) -> bool:
        return len(self.utterances) == 0

    def get_utterance(self, utterance_id: str) -> NormalizedUtterance | None:
        for u in self.utterances:
            if u.utterance_id == utterance_id:
                return u
        return None


_AGENT_LABELS = {"agent", "assistant", "bot", "ai", "voice_agent", "representative", "rep"}
_USER_LABELS = {"user", "caller", "customer", "client", "human", "patient", "member"}
_SYSTEM_LABELS = {"system", "ivr", "platform", "orchestrator"}


def normalize_speaker(raw_speaker: str | None) -> SpeakerRole:
    """Map heterogeneous speaker labels to a canonical SpeakerRole."""
    if not raw_speaker:
        return SpeakerRole.UNKNOWN
    cleaned = raw_speaker.strip().lower()
    if cleaned in _AGENT_LABELS:
        return SpeakerRole.AGENT
    if cleaned in _USER_LABELS:
        return SpeakerRole.USER
    if cleaned in _SYSTEM_LABELS:
        return SpeakerRole.SYSTEM
    return SpeakerRole.UNKNOWN


def parse_timestamp(value: Any) -> tuple[datetime | None, str | None]:
    """Parse ISO-8601 strings or numeric epoch timestamps into UTC datetime."""
    if value is None:
        return None, None
    if isinstance(value, datetime):
        return (value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)), None
    if isinstance(value, (int, float)):
        try:
            # Heuristic: > 1e12 is milliseconds
            ts = value / 1000.0 if value > 1e12 else float(value)
            return datetime.fromtimestamp(ts, tz=UTC), None
        except (ValueError, OSError, OverflowError) as exc:
            return None, f"Invalid numeric timestamp '{value}': {exc}"
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None, None
        try:
            if raw.endswith("Z"):
                raw = raw[:-1] + "+00:00"
            dt = datetime.fromisoformat(raw)
            return (dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)), None
        except ValueError as exc:
            return None, f"Invalid ISO timestamp '{value}': {exc}"
    return None, f"Unsupported timestamp type: {type(value).__name__}"


class TranscriptNormalizer:
    """Normalizes raw call records into NormalizedCall while preserving traceability."""

    @staticmethod
    def compute_payload_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def normalize(self, raw_payload: dict[str, Any], *, tenant_id: str) -> NormalizedCall:
        """
        Normalize a raw call dictionary into a NormalizedCall.

        Never silently discards source data; records warnings for missing or
        inconsistent fields instead of dropping turns.
        """
        if not isinstance(raw_payload, dict):
            raise ValidationError("Call payload must be a JSON object")

        warnings: list[str] = []

        call_id = str(raw_payload.get("call_id") or "").strip()
        if not call_id:
            raise ValidationError("Missing required field: call_id")

        agent_id = str(raw_payload.get("agent_id") or "").strip()
        if not agent_id:
            raise ValidationError("Missing required field: agent_id")

        session_id = str(raw_payload.get("session_id") or call_id).strip()
        if not raw_payload.get("session_id"):
            warnings.append("Missing session_id; defaulted to call_id")

        call_ts, ts_err = parse_timestamp(raw_payload.get("timestamp"))
        if ts_err:
            warnings.append(f"Call timestamp warning: {ts_err}")
        if call_ts is None:
            call_ts = datetime.now(UTC)
            warnings.append("Missing call timestamp; defaulted to ingestion UTC time")

        utterances = self._normalize_utterances(raw_payload, warnings)
        tool_invocations = self._normalize_tools(raw_payload, warnings)

        expected_workflow = [
            str(step).strip()
            for step in (raw_payload.get("expected_workflow") or [])
            if str(step).strip()
        ]
        applicable_invariants = [
            str(inv).strip()
            for inv in (raw_payload.get("applicable_invariants") or [])
            if str(inv).strip()
        ]
        metadata = raw_payload.get("metadata")
        if metadata is None:
            metadata = {}
        elif not isinstance(metadata, dict):
            warnings.append("Malformed metadata field; wrapped into raw_metadata")
            metadata = {"raw_metadata": metadata}

        return NormalizedCall(
            call_id=call_id,
            tenant_id=tenant_id,
            agent_id=agent_id,
            session_id=session_id,
            timestamp=call_ts,
            utterances=utterances,
            tool_invocations=tool_invocations,
            expected_workflow=expected_workflow,
            applicable_invariants=applicable_invariants,
            metadata=metadata,
            normalization_warnings=warnings,
            raw_payload_sha256=self.compute_payload_hash(raw_payload),
            raw_payload=raw_payload,
        )

    def _normalize_utterances(
        self, raw_payload: dict[str, Any], warnings: list[str]
    ) -> list[NormalizedUtterance]:
        transcript = raw_payload.get("conversation_transcript")
        utterances: list[NormalizedUtterance] = []

        if transcript is None:
            # Fallback: construct from user_messages + agent_responses
            user_msgs = raw_payload.get("user_messages") or []
            agent_msgs = raw_payload.get("agent_responses") or []
            if not isinstance(user_msgs, list) or not isinstance(agent_msgs, list):
                raise ValidationError("user_messages and agent_responses must be lists")
            max_len = max(len(user_msgs), len(agent_msgs))
            seq = 0
            for idx in range(max_len):
                if idx < len(user_msgs):
                    utterances.append(
                        self._build_utterance(
                            seq=seq,
                            raw_item=user_msgs[idx],
                            default_speaker="user",
                            warnings=warnings,
                        )
                    )
                    seq += 1
                if idx < len(agent_msgs):
                    utterances.append(
                        self._build_utterance(
                            seq=seq,
                            raw_item=agent_msgs[idx],
                            default_speaker="agent",
                            warnings=warnings,
                        )
                    )
                    seq += 1
        else:
            if not isinstance(transcript, list):
                raise ValidationError("conversation_transcript must be a list")
            for seq, item in enumerate(transcript):
                utterances.append(
                    self._build_utterance(
                        seq=seq,
                        raw_item=item,
                        default_speaker="unknown",
                        warnings=warnings,
                    )
                )

        if not utterances:
            warnings.append("Empty conversation transcript")

        # Check timestamp monotonicity without reordering (preserve message ordering)
        prev_ts: datetime | None = None
        for u in utterances:
            if u.timestamp is not None:
                if prev_ts is not None and u.timestamp < prev_ts:
                    warnings.append(
                        f"Non-monotonic timestamp at sequence {u.sequence} ({u.utterance_id})"
                    )
                prev_ts = u.timestamp

        return utterances

    def _build_utterance(
        self,
        *,
        seq: int,
        raw_item: Any,
        default_speaker: str,
        warnings: list[str],
    ) -> NormalizedUtterance:
        if isinstance(raw_item, str):
            raw_dict: dict[str, Any] = {"speaker": default_speaker, "text": raw_item}
        elif isinstance(raw_item, dict):
            raw_dict = raw_item
        else:
            raise ValidationError(
                f"Malformed transcript entry at sequence {seq}: expected dict or str"
            )

        raw_speaker = str(raw_dict.get("speaker") or raw_dict.get("role") or default_speaker)
        speaker = normalize_speaker(raw_speaker)
        if speaker == SpeakerRole.UNKNOWN:
            warnings.append(f"Unrecognized speaker label '{raw_speaker}' at sequence {seq}")

        text = raw_dict.get("text")
        if text is None:
            text = raw_dict.get("content") or raw_dict.get("message") or ""
            if not text:
                warnings.append(f"Missing text at sequence {seq}")
        text = str(text)

        utt_id = str(raw_dict.get("utterance_id") or f"utt-{seq:04d}-{uuid.uuid5(uuid.NAMESPACE_OID, f'{seq}:{text[:32]}').hex[:8]}")

        ts, ts_err = parse_timestamp(raw_dict.get("timestamp"))
        if ts_err:
            warnings.append(f"Utterance {seq} timestamp warning: {ts_err}")

        start_ms = raw_dict.get("start_ms")
        end_ms = raw_dict.get("end_ms")
        if start_ms is None:
            start_ms = seq * 1000
        if end_ms is None:
            end_ms = max(int(start_ms) + 500, int(start_ms))

        start_ms_int = max(0, int(start_ms))
        end_ms_int = max(start_ms_int, int(end_ms))
        if int(end_ms) < int(start_ms):
            warnings.append(f"Clamped inverted start_ms/end_ms at sequence {seq}")

        return NormalizedUtterance(
            utterance_id=utt_id,
            sequence=seq,
            speaker=speaker,
            raw_speaker=raw_speaker,
            text=text,
            timestamp=ts,
            start_ms=start_ms_int,
            end_ms=end_ms_int,
            raw_data=raw_dict,
        )

    def _normalize_tools(
        self, raw_payload: dict[str, Any], warnings: list[str]
    ) -> list[ToolInvocation]:
        raw_tools = raw_payload.get("tool_invocations") or []
        if not isinstance(raw_tools, list):
            raise ValidationError("tool_invocations must be a list")

        result: list[ToolInvocation] = []
        for idx, item in enumerate(raw_tools):
            if not isinstance(item, dict):
                raise ValidationError(f"Malformed tool_invocation at index {idx}")
            tool_name = str(item.get("tool_name") or item.get("name") or "").strip()
            if not tool_name:
                warnings.append(f"Tool invocation at index {idx} missing tool_name")
                tool_name = "unknown_tool"
            ts, ts_err = parse_timestamp(item.get("timestamp"))
            if ts_err:
                warnings.append(f"Tool invocation {idx} timestamp warning: {ts_err}")
            args = item.get("arguments")
            if args is None:
                args = {}
            elif not isinstance(args, dict):
                args = {"raw_arguments": args}
            result.append(
                ToolInvocation(
                    tool_name=tool_name,
                    arguments=args,
                    authorized=item.get("authorized"),
                    status=str(item.get("status") or "unknown").lower(),
                    reported_success=item.get("reported_success"),
                    timestamp=ts,
                    sequence=item.get("sequence"),
                    idempotency_token=item.get("idempotency_token"),
                    raw_data=item,
                )
            )
        return result
