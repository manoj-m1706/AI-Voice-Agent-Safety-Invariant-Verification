"""
Unit tests for VoiceGuard database models.
"""

import uuid

from sqlalchemy import inspect

from voiceguard.db.models import (
    AuditLog,
    Call,
    CallEvent,
    CallStatus,
    Evaluation,
    EvaluationStatus,
    Policy,
    Tenant,
    ViolationSeverity,
)


class TestEnums:
    """Test enum values."""

    def test_call_status_values(self):
        """Test CallStatus enum values."""
        assert CallStatus.PENDING == "pending"
        assert CallStatus.QUEUED == "queued"
        assert CallStatus.PROCESSING == "processing"
        assert CallStatus.COMPLETED == "completed"
        assert CallStatus.FAILED == "failed"
        assert CallStatus.DUPLICATE == "duplicate"

    def test_violation_severity_values(self):
        """Test ViolationSeverity enum values."""
        assert ViolationSeverity.CRITICAL == "critical"
        assert ViolationSeverity.HIGH == "high"
        assert ViolationSeverity.MEDIUM == "medium"
        assert ViolationSeverity.LOW == "low"
        assert ViolationSeverity.INFO == "info"

    def test_evaluation_status_values(self):
        """Test EvaluationStatus enum values."""
        assert EvaluationStatus.SAFE == "safe"
        assert EvaluationStatus.VIOLATION == "violation"
        assert EvaluationStatus.INCOMPLETE == "incomplete"
        assert EvaluationStatus.ERROR == "error"


class TestTenantModel:
    """Test Tenant model."""

    def test_tenant_creation(self):
        """Test creating a tenant instance."""
        tenant = Tenant(
            name="Test Tenant",
            slug="test-tenant",
            is_active=True,
            retention_days=2555,
        )

        assert tenant.name == "Test Tenant"
        assert tenant.slug == "test-tenant"
        assert tenant.is_active is True
        assert tenant.retention_days == 2555
        assert tenant.id is None  # Not set until persisted
        assert tenant.created_at is None
        assert tenant.updated_at is None

    def test_tenant_defaults(self):
        """Test tenant default values."""
        tenant = Tenant(name="Test", slug="test")

        assert tenant.is_active is True
        assert tenant.retention_days == 2555

    def test_tenant_table_name(self):
        """Test tenant table name."""
        assert Tenant.__tablename__ == "tenants"

    def test_tenant_columns(self):
        """Test tenant column definitions."""
        mapper = inspect(Tenant)
        columns = {c.key for c in mapper.columns}

        expected = {
            "id",
            "name",
            "slug",
            "is_active",
            "retention_days",
            "created_at",
            "updated_at",
        }
        assert columns == expected

    def test_tenant_indexes(self):
        """Test tenant indexes."""
        mapper = inspect(Tenant)
        indexes = {idx.name for idx in mapper.tables[0].indexes}

        assert "ix_tenants_slug_active" in indexes


class TestCallModel:
    """Test Call model."""

    def test_call_creation(self):
        """Test creating a call instance."""
        tenant_id = uuid.uuid4()
        agent_id = uuid.uuid4()
        idempotency_key = uuid.uuid4()

        call = Call(
            tenant_id=tenant_id,
            agent_id=agent_id,
            caller_id="+15551234567",
            idempotency_key=idempotency_key,
            status=CallStatus.PENDING,
            audio_format="wav",
            audio_size_bytes=1024000,
            audio_sha256="a" * 64,
            audio_object_key="calls/test/audio.wav",
        )

        assert call.tenant_id == tenant_id
        assert call.agent_id == agent_id
        assert call.caller_id == "+15551234567"
        assert call.idempotency_key == idempotency_key
        assert call.status == CallStatus.PENDING
        assert call.audio_format == "wav"
        assert call.audio_size_bytes == 1024000
        assert call.audio_sha256 == "a" * 64
        assert call.audio_object_key == "calls/test/audio.wav"

    def test_call_defaults(self):
        """Test call default values."""
        call = Call(
            tenant_id=uuid.uuid4(),
            agent_id=uuid.uuid4(),
            idempotency_key=uuid.uuid4(),
            audio_format="wav",
            audio_size_bytes=1000,
            audio_sha256="a" * 64,
            audio_object_key="test.wav",
        )

        assert call.status == CallStatus.PENDING
        assert call.duration_seconds is None
        assert call.direction is None
        assert call.error_message is None
        assert call.tags == {}

    def test_call_table_name(self):
        """Test call table name."""
        assert Call.__tablename__ == "calls"

    def test_call_columns(self):
        """Test call column definitions."""
        mapper = inspect(Call)
        columns = {c.key for c in mapper.columns}

        expected = {
            "id",
            "tenant_id",
            "agent_id",
            "caller_id",
            "idempotency_key",
            "status",
            "audio_format",
            "audio_size_bytes",
            "audio_sha256",
            "audio_object_key",
            "duration_seconds",
            "direction",
            "started_at",
            "completed_at",
            "error_message",
            "tags",
            "created_at",
            "updated_at",
        }
        assert columns == expected

    def test_call_indexes(self):
        """Test call indexes and constraints."""
        mapper = inspect(Call)
        indexes = {idx.name for idx in mapper.tables[0].indexes}
        constraints = {c.name for c in mapper.tables[0].constraints}

        assert "uq_calls_idempotency_key" in constraints
        assert "ix_calls_tenant_status" in indexes
        assert "ix_calls_agent_created" in indexes
        assert "ix_calls_audio_sha256" in indexes


class TestCallEventModel:
    """Test CallEvent model."""

    def test_call_event_creation(self):
        """Test creating a call event instance."""
        call_id = uuid.uuid4()
        event_idempotency_key = uuid.uuid4()

        event = CallEvent(
            call_id=call_id,
            event_type="transcription",
            sequence=1,
            payload={"text": "Hello world", "speaker": "agent"},
            event_idempotency_key=event_idempotency_key,
        )

        assert event.call_id == call_id
        assert event.event_type == "transcription"
        assert event.sequence == 1
        assert event.payload == {"text": "Hello world", "speaker": "agent"}
        assert event.event_idempotency_key == event_idempotency_key

    def test_call_event_table_name(self):
        """Test call event table name."""
        assert CallEvent.__tablename__ == "call_events"

    def test_call_event_indexes(self):
        """Test call event indexes and constraints."""
        mapper = inspect(CallEvent)
        indexes = {idx.name for idx in mapper.tables[0].indexes}
        constraints = {c.name for c in mapper.tables[0].constraints}

        assert "uq_call_events_idempotency" in constraints
        assert "ix_call_events_call_sequence" in indexes
        assert "ix_call_events_type" in indexes


class TestPolicyModel:
    """Test Policy model."""

    def test_policy_creation(self):
        """Test creating a policy instance."""
        tenant_id = uuid.uuid4()

        policy = Policy(
            tenant_id=tenant_id,
            version="1.0",
            name="Test Policy",
            description="Test description",
            rules={"pii_detection": {"enabled": True}},
            raw_yaml="rules:\n  pii_detection:\n    enabled: true",
            is_active=True,
            git_commit_sha="abc123",
        )

        assert policy.tenant_id == tenant_id
        assert policy.version == "1.0"
        assert policy.name == "Test Policy"
        assert policy.description == "Test description"
        assert policy.rules == {"pii_detection": {"enabled": True}}
        assert policy.raw_yaml == "rules:\n  pii_detection:\n    enabled: true"
        assert policy.is_active is True
        assert policy.git_commit_sha == "abc123"

    def test_policy_defaults(self):
        """Test policy default values."""
        policy = Policy(
            tenant_id=uuid.uuid4(),
            version="1.0",
            name="Test",
            rules={},
        )

        assert policy.is_active is True
        assert policy.description is None
        assert policy.raw_yaml is None
        assert policy.git_commit_sha is None

    def test_policy_table_name(self):
        """Test policy table name."""
        assert Policy.__tablename__ == "policies"

    def test_policy_indexes(self):
        """Test policy indexes and constraints."""
        mapper = inspect(Policy)
        indexes = {idx.name for idx in mapper.tables[0].indexes}
        constraints = {c.name for c in mapper.tables[0].constraints}

        assert "uq_policies_tenant_version" in constraints
        assert "ix_policies_tenant_active" in indexes


class TestEvaluationModel:
    """Test Evaluation model."""

    def test_evaluation_creation(self):
        """Test creating an evaluation instance."""
        call_id = uuid.uuid4()
        policy_id = uuid.uuid4()

        evaluation = Evaluation(
            call_id=call_id,
            policy_id=policy_id,
            status=EvaluationStatus.INCOMPLETE,
            policy_version="1.0",
            violations=[{"type": "pii", "severity": "high"}],
            invariants_passed=False,
            invariant_failures=[{"invariant": "no_pii", "details": "Found SSN"}],
            ai_augmentation={"model": "llama3.1:8b", "confidence": 0.9},
            duration_ms=150,
        )

        assert evaluation.call_id == call_id
        assert evaluation.policy_id == policy_id
        assert evaluation.status == EvaluationStatus.INCOMPLETE
        assert evaluation.policy_version == "1.0"
        assert evaluation.violations == [{"type": "pii", "severity": "high"}]
        assert evaluation.invariants_passed is False
        assert evaluation.invariant_failures == [{"invariant": "no_pii", "details": "Found SSN"}]
        assert evaluation.ai_augmentation == {"model": "llama3.1:8b", "confidence": 0.9}
        assert evaluation.duration_ms == 150

    def test_evaluation_defaults(self):
        """Test evaluation default values."""
        evaluation = Evaluation(
            call_id=uuid.uuid4(),
            policy_id=uuid.uuid4(),
            policy_version="1.0",
        )

        assert evaluation.status == EvaluationStatus.INCOMPLETE
        assert evaluation.violations == []
        assert evaluation.invariants_passed is False
        assert evaluation.invariant_failures == []
        assert evaluation.ai_augmentation is None
        assert evaluation.duration_ms == 0

    def test_evaluation_table_name(self):
        """Test evaluation table name."""
        assert Evaluation.__tablename__ == "evaluations"

    def test_evaluation_indexes(self):
        """Test evaluation indexes."""
        mapper = inspect(Evaluation)
        indexes = {idx.name for idx in mapper.tables[0].indexes}

        assert "ix_evaluations_policy_status" in indexes
        assert "ix_evaluations_evaluated_at" in indexes


class TestAuditLogModel:
    """Test AuditLog model."""

    def test_audit_log_creation(self):
        """Test creating an audit log instance."""
        evaluation_id = uuid.uuid4()
        call_id = uuid.uuid4()
        tenant_id = uuid.uuid4()
        prev_hash = b"prev_hash_32_bytes_long_value__"
        row_hash = b"row_hash_32_bytes_long_value___"

        audit = AuditLog(
            evaluation_id=evaluation_id,
            call_id=call_id,
            tenant_id=tenant_id,
            policy_version="1.0",
            status="safe",
            violations_json={"pii": []},
            invariants_passed=True,
            prev_hash=prev_hash,
            row_hash=row_hash,
        )

        assert audit.evaluation_id == evaluation_id
        assert audit.call_id == call_id
        assert audit.tenant_id == tenant_id
        assert audit.policy_version == "1.0"
        assert audit.status == "safe"
        assert audit.violations_json == {"pii": []}
        assert audit.invariants_passed is True
        assert audit.prev_hash == prev_hash
        assert audit.row_hash == row_hash

    def test_audit_log_table_name(self):
        """Test audit log table name."""
        assert AuditLog.__tablename__ == "audit_log"

    def test_audit_log_indexes(self):
        """Test audit log indexes."""
        mapper = inspect(AuditLog)
        indexes = {idx.name for idx in mapper.tables[0].indexes}

        assert "ix_audit_log_tenant_created" in indexes
        assert "ix_audit_log_evaluation" in indexes


class TestRelationships:
    """Test model relationships are defined."""

    def test_tenant_relationships(self):
        """Test Tenant relationship definitions."""
        mapper = inspect(Tenant)
        relationships = {r.key for r in mapper.relationships}

        assert "calls" in relationships
        assert "policies" in relationships

    def test_call_relationships(self):
        """Test Call relationship definitions."""
        mapper = inspect(Call)
        relationships = {r.key for r in mapper.relationships}

        assert "tenant" in relationships
        assert "evaluation" in relationships
        assert "events" in relationships

    def test_policy_relationships(self):
        """Test Policy relationship definitions."""
        mapper = inspect(Policy)
        relationships = {r.key for r in mapper.relationships}

        assert "tenant" in relationships
        assert "evaluations" in relationships

    def test_evaluation_relationships(self):
        """Test Evaluation relationship definitions."""
        mapper = inspect(Evaluation)
        relationships = {r.key for r in mapper.relationships}

        assert "call" in relationships
        assert "policy" in relationships
