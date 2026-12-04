"""
VoiceGuard Domain Exceptions.

Explicit exception hierarchy for ingestion, normalization, evaluation,
invariant verification, authentication, and tenant isolation.
"""


class VoiceGuardError(Exception):
    """Base exception for all VoiceGuard domain errors."""

    def __init__(self, message: str, *, code: str = "voiceguard_error") -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class ValidationError(VoiceGuardError):
    """Raised when input data fails schema or semantic validation."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="validation_error")


class DuplicateCallError(VoiceGuardError):
    """Raised when a duplicate call or idempotency key is detected."""

    def __init__(self, message: str, *, existing_call_id: str | None = None) -> None:
        super().__init__(message, code="duplicate_call")
        self.existing_call_id = existing_call_id


class TenantIsolationError(VoiceGuardError):
    """Raised when a cross-tenant access attempt is detected."""

    def __init__(self, message: str = "Cross-tenant access denied") -> None:
        super().__init__(message, code="tenant_isolation_violation")


class AuthenticationError(VoiceGuardError):
    """Raised when authentication credentials are missing or invalid."""

    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, code="authentication_error")


class AuthorizationError(VoiceGuardError):
    """Raised when an authenticated principal lacks required permissions."""

    def __init__(self, message: str = "Permission denied") -> None:
        super().__init__(message, code="authorization_error")


class EvaluationError(VoiceGuardError):
    """Raised when an evaluation stage fails unexpectedly."""

    def __init__(self, message: str) -> None:
        super().__init__(message, code="evaluation_error")


class InvariantViolationError(VoiceGuardError):
    """Raised when a core system safety invariant is violated."""

    def __init__(self, invariant_id: str, message: str) -> None:
        super().__init__(f"[{invariant_id}] {message}", code="invariant_violation")
        self.invariant_id = invariant_id
