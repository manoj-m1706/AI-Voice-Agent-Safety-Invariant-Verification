"""
VoiceGuard Database Models

SQLAlchemy models for all persistent entities.
Uses UUIDv7 for primary keys where appropriate.
"""

import enum
import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from voiceguard.db.session import Base


class CallStatus(str, enum.Enum):
    """Call processing status."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    DUPLICATE = "duplicate"


class ViolationSeverity(str, enum.Enum):
    """Violation severity levels."""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class EvaluationStatus(str, enum.Enum):
    """Final evaluation status."""

    SAFE = "safe"
    VIOLATION = "violation"
    INCOMPLETE = "incomplete"
    ERROR = "error"


class Tenant(Base):
    """Tenant/organization entity."""

    __tablename__ = "tenants"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    retention_days: Mapped[int] = mapped_column(default=2555, nullable=False)  # 7 years
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("is_active", True)
        kwargs.setdefault("retention_days", 2555)
        super().__init__(**kwargs)

    # Relationships
    calls: Mapped[list["Call"]] = relationship(back_populates="tenant", lazy="dynamic")
    policies: Mapped[list["Policy"]] = relationship(back_populates="tenant", lazy="dynamic")

    __table_args__ = (Index("ix_tenants_slug_active", "slug", "is_active"),)


class Call(Base):
    """Call recording metadata."""

    __tablename__ = "calls"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    agent_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    caller_id: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    idempotency_key: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), unique=True, nullable=False, index=True
    )
    status: Mapped[CallStatus] = mapped_column(
        Enum(CallStatus), default=CallStatus.PENDING, nullable=False, index=True
    )
    audio_format: Mapped[str] = mapped_column(String(20), nullable=False)
    audio_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    audio_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    audio_object_key: Mapped[str] = mapped_column(String(512), nullable=False)
    duration_seconds: Mapped[int | None] = mapped_column(nullable=True)
    direction: Mapped[str | None] = mapped_column(String(20), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    tags: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", CallStatus.PENDING)
        kwargs.setdefault("tags", {})
        super().__init__(**kwargs)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="calls")
    evaluation: Mapped[Optional["Evaluation"]] = relationship(back_populates="call", uselist=False)
    events: Mapped[list["CallEvent"]] = relationship(back_populates="call", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("idempotency_key", name="uq_calls_idempotency_key"),
        Index("ix_calls_tenant_status", "tenant_id", "status"),
        Index("ix_calls_agent_created", "agent_id", "created_at"),
        Index("ix_calls_audio_sha256", "audio_sha256"),
    )


class CallEvent(Base):
    """Individual events within a call (transcription segments, etc.)."""

    __tablename__ = "call_events"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    call_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("calls.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    sequence: Mapped[int] = mapped_column(nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    event_idempotency_key: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    call: Mapped["Call"] = relationship(back_populates="events")

    __table_args__ = (
        UniqueConstraint("call_id", "event_idempotency_key", name="uq_call_events_idempotency"),
        Index("ix_call_events_call_sequence", "call_id", "sequence"),
        Index("ix_call_events_type", "event_type"),
    )


class Policy(Base):
    """Policy rule set for a tenant."""

    __tablename__ = "policies"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    raw_yaml: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    git_commit_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("is_active", True)
        super().__init__(**kwargs)

    # Relationships
    tenant: Mapped["Tenant"] = relationship(back_populates="policies")
    evaluations: Mapped[list["Evaluation"]] = relationship(back_populates="policy", lazy="dynamic")

    __table_args__ = (
        UniqueConstraint("tenant_id", "version", name="uq_policies_tenant_version"),
        Index("ix_policies_tenant_active", "tenant_id", "is_active"),
    )


class Evaluation(Base):
    """Evaluation result for a call."""

    __tablename__ = "evaluations"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    call_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("calls.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    policy_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("policies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status: Mapped[EvaluationStatus] = mapped_column(
        Enum(EvaluationStatus), default=EvaluationStatus.INCOMPLETE, nullable=False, index=True
    )
    policy_version: Mapped[str] = mapped_column(String(50), nullable=False)
    violations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    invariants_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    invariant_failures: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    ai_augmentation: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    duration_ms: Mapped[int] = mapped_column(default=0, nullable=False)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", EvaluationStatus.INCOMPLETE)
        kwargs.setdefault("violations", [])
        kwargs.setdefault("invariants_passed", False)
        kwargs.setdefault("invariant_failures", [])
        kwargs.setdefault("duration_ms", 0)
        super().__init__(**kwargs)

    # Relationships
    call: Mapped["Call"] = relationship(back_populates="evaluation")
    policy: Mapped["Policy"] = relationship(back_populates="evaluations")

    __table_args__ = (
        Index("ix_evaluations_policy_status", "policy_id", "status"),
        Index("ix_evaluations_evaluated_at", "evaluated_at"),
    )


class AuditLog(Base):
    """Immutable audit log with hash chaining."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        primary_key=True,
        autoincrement=True,
    )
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("evaluations.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    call_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False, index=True)
    tenant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("tenants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    policy_version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    violations_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    invariants_passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    prev_hash: Mapped[bytes] = mapped_column(nullable=False)
    row_hash: Mapped[bytes] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        Index("ix_audit_log_tenant_created", "tenant_id", "created_at"),
        Index("ix_audit_log_evaluation", "evaluation_id"),
    )
