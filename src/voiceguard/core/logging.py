"""
VoiceGuard Structured Logging Configuration

Configures structlog for JSON-structured logging with context binding.
Supports both development (pretty) and production (JSON) formats.
"""

import logging
import sys

import structlog
from structlog.types import EventDict, WrappedLogger

from voiceguard.core.config import settings


def add_app_context(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Add application context to all log entries."""
    event_dict["app"] = settings.app_name
    event_dict["env"] = settings.app_env
    return event_dict


def add_tenant_context(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Add tenant context if available in contextvars."""
    # Tenant context would be set via middleware
    return event_dict


def sanitize_secrets(logger: WrappedLogger, method_name: str, event_dict: EventDict) -> EventDict:
    """Remove sensitive fields from log entries."""
    sensitive_keys = {
        "password",
        "secret",
        "token",
        "authorization",
        "api_key",
        "access_key",
        "private_key",
        "secret_key",
        "credential",
    }
    for key in list(event_dict.keys()):
        if any(sensitive in key.lower() for sensitive in sensitive_keys):
            event_dict[key] = "***REDACTED***"
    return event_dict


def setup_logging() -> None:
    """Configure structlog for the application."""
    # Standard library logging configuration
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, settings.log_level.upper()),
    )

    # Structlog processors
    shared_processors = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
        add_app_context,
        add_tenant_context,
        sanitize_secrets,
    ]

    if settings.log_format == "json":
        # Production: JSON output
        processors = shared_processors + [
            structlog.processors.dict_tracebacks,
            structlog.processors.JSONRenderer(),
        ]
    else:
        # Development: Pretty console output
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True),
        ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.BoundLogger,
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )

    # Set third-party loggers to WARNING to reduce noise
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("redis").setLevel(logging.WARNING)
    logging.getLogger("minio").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)


def get_logger(name: str) -> structlog.BoundLogger:
    """Get a structured logger instance."""
    return structlog.get_logger(name).bind(logger_name=name)


class LoggerMixin:
    """Mixin to add structured logging to classes."""

    @property
    def logger(self) -> structlog.BoundLogger:
        if not hasattr(self, "_logger"):
            self._logger = get_logger(self.__class__.__module__ + "." + self.__class__.__name__)
        return self._logger


# Context variable helpers for request-scoped logging
import contextvars

request_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "request_id", default=None
)
tenant_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "tenant_id", default=None
)
call_id_var: contextvars.ContextVar[str | None] = contextvars.ContextVar("call_id", default=None)


def bind_request_context(
    request_id: str, tenant_id: str | None = None, call_id: str | None = None
) -> None:
    """Bind request context for structured logging."""
    request_id_var.set(request_id)
    tenant_id_var.set(tenant_id)
    call_id_var.set(call_id)

    structlog.contextvars.bind_contextvars(
        request_id=request_id,
        tenant_id=tenant_id,
        call_id=call_id,
    )


def clear_request_context() -> None:
    """Clear request context."""
    request_id_var.set(None)
    tenant_id_var.set(None)
    call_id_var.set(None)
    structlog.contextvars.clear_contextvars()
