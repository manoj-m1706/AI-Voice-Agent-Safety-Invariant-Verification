"""
Unit tests for VoiceGuard structured logging module.
"""

import json
import logging
from unittest.mock import MagicMock, patch

import structlog

from voiceguard.core.config import settings
from voiceguard.core.logging import (
    LoggerMixin,
    add_app_context,
    add_tenant_context,
    bind_request_context,
    call_id_var,
    clear_request_context,
    get_logger,
    request_id_var,
    sanitize_secrets,
    setup_logging,
    tenant_id_var,
)


class TestLoggingSetup:
    """Test logging setup and configuration."""

    def test_setup_logging_configures_structlog(self):
        """Test that setup_logging configures structlog."""
        # Should not raise
        setup_logging()

        # Verify structlog is configured
        logger = structlog.get_logger("test")
        assert logger is not None

    def test_setup_logging_sets_log_level(self):
        """Test that log level is set from settings."""
        with patch("voiceguard.core.logging.settings") as mock_settings:
            mock_settings.log_level = "DEBUG"
            mock_settings.log_format = "json"
            mock_settings.app_name = "TestApp"
            mock_settings.app_env = "test"

            with patch("logging.basicConfig") as mock_basic:
                setup_logging()
                mock_basic.assert_called_once()
                args, kwargs = mock_basic.call_args
                assert kwargs["level"] == logging.DEBUG

    def test_setup_logging_json_format(self):
        """Test JSON format configuration."""
        with patch("voiceguard.core.logging.settings") as mock_settings:
            mock_settings.log_level = "INFO"
            mock_settings.log_format = "json"
            mock_settings.app_name = "TestApp"
            mock_settings.app_env = "test"

            with patch("structlog.configure") as mock_configure:
                setup_logging()
                mock_configure.assert_called_once()
                args, kwargs = mock_configure.call_args
                processors = kwargs["processors"]
                # Check that JSONRenderer is in processors
                has_json_renderer = any("JSONRenderer" in str(p) for p in processors)
                assert has_json_renderer

    def test_setup_logging_pretty_format(self):
        """Test pretty console format configuration."""
        with patch("voiceguard.core.logging.settings") as mock_settings:
            mock_settings.log_level = "INFO"
            mock_settings.log_format = "console"
            mock_settings.app_name = "TestApp"
            mock_settings.app_env = "test"

            with patch("structlog.configure") as mock_configure:
                setup_logging()
                mock_configure.assert_called_once()
                args, kwargs = mock_configure.call_args
                processors = kwargs["processors"]
                # Check that ConsoleRenderer is in processors
                has_console_renderer = any("ConsoleRenderer" in str(p) for p in processors)
                assert has_console_renderer

    def test_setup_logging_silences_third_party(self):
        """Test that third-party loggers are silenced."""
        with patch("logging.getLogger") as mock_get_logger:
            mock_logger = MagicMock()
            mock_get_logger.return_value = mock_logger
            setup_logging()

            # Check that third-party loggers were set to WARNING
            third_party = [
                "uvicorn.access",
                "sqlalchemy.engine",
                "redis",
                "minio",
                "httpx",
                "httpcore",
            ]
            for logger_name in third_party:
                mock_get_logger.assert_any_call(logger_name)

            # Verify setLevel was called with WARNING
            assert mock_logger.setLevel.call_count >= len(third_party)
            for call in mock_logger.setLevel.call_args_list:
                assert call[0][0] == logging.WARNING


class TestProcessors:
    """Test individual log processors."""

    def test_add_app_context(self):
        """Test add_app_context processor."""
        event_dict = {"message": "test"}
        result = add_app_context(None, "info", event_dict)
        assert result["app"] == settings.app_name
        assert result["env"] == settings.app_env
        assert result["message"] == "test"

    def test_add_tenant_context(self):
        """Test add_tenant_context processor."""
        event_dict = {"message": "test"}
        result = add_tenant_context(None, "info", event_dict)
        # Tenant context not set by default, just passes through
        assert result == event_dict

    def test_sanitize_secrets(self):
        """Test secret sanitization processor."""
        event_dict = {
            "message": "test",
            "password": "secret123",
            "api_key": "key123",
            "normal_field": "value",
            "Authorization": "Bearer token",
        }
        result = sanitize_secrets(None, "info", event_dict)
        assert result["password"] == "***REDACTED***"
        assert result["api_key"] == "***REDACTED***"
        assert result["Authorization"] == "***REDACTED***"
        assert result["normal_field"] == "value"
        assert result["message"] == "test"

    def test_sanitize_secrets_case_insensitive(self):
        """Test secret sanitization is case insensitive."""
        event_dict = {"PASSWORD": "secret", "Api_Key": "key"}
        result = sanitize_secrets(None, "info", event_dict)
        assert result["PASSWORD"] == "***REDACTED***"
        assert result["Api_Key"] == "***REDACTED***"


class TestLogger:
    """Test logger functionality."""

    def test_get_logger(self):
        """Test get_logger returns bound logger."""
        logger = get_logger("test.module")
        assert isinstance(logger, structlog.BoundLogger)

    def test_logger_mixin(self):
        """Test LoggerMixin provides logger property."""

        class TestClass(LoggerMixin):
            pass

        obj = TestClass()
        logger = obj.logger
        assert isinstance(logger, structlog.BoundLogger)
        # Second access returns cached logger
        assert obj.logger is logger

    def test_logger_mixin_named_correctly(self):
        """Test LoggerMixin logger is named after class."""

        class MyTestClass(LoggerMixin):
            pass

        obj = MyTestClass()
        # Logger name should include class name
        assert "MyTestClass" in str(obj.logger._context)


class TestRequestContext:
    """Test request context binding."""

    def test_bind_request_context(self):
        """Test binding request context."""
        bind_request_context("req-123", "tenant-456", "call-789")

        assert request_id_var.get() == "req-123"
        assert tenant_id_var.get() == "tenant-456"
        assert call_id_var.get() == "call-789"

        # Check structlog context vars
        ctx = structlog.contextvars.get_contextvars()
        assert ctx.get("request_id") == "req-123"
        assert ctx.get("tenant_id") == "tenant-456"
        assert ctx.get("call_id") == "call-789"

    def test_bind_request_context_optional_fields(self):
        """Test binding with optional fields."""
        bind_request_context("req-123")

        assert request_id_var.get() == "req-123"
        assert tenant_id_var.get() is None
        assert call_id_var.get() is None

    def test_clear_request_context(self):
        """Test clearing request context."""
        bind_request_context("req-123", "tenant-456", "call-789")
        clear_request_context()

        assert request_id_var.get() is None
        assert tenant_id_var.get() is None
        assert call_id_var.get() is None

        ctx = structlog.contextvars.get_contextvars()
        assert "request_id" not in ctx
        assert "tenant_id" not in ctx
        assert "call_id" not in ctx


class TestStructuredOutput:
    """Test structured log output."""

    def test_json_output_structure(self, capsys):
        """Test JSON log output structure."""
        with patch("voiceguard.core.logging.settings") as mock_settings:
            mock_settings.log_level = "INFO"
            mock_settings.log_format = "json"
            mock_settings.app_name = "TestApp"
            mock_settings.app_env = "test"

            setup_logging()
            logger = get_logger("test")

            # Capture stdout
            logger.info("test message", key1="value1", key2=42)

            captured = capsys.readouterr()
            # Parse JSON output
            log_entry = json.loads(captured.out.strip())

            assert log_entry["event"] == "test message"
            assert log_entry["key1"] == "value1"
            assert log_entry["key2"] == 42
            assert log_entry["level"] == "info"
            assert log_entry["app"] == "TestApp"
            assert log_entry["env"] == "test"
            assert "timestamp" in log_entry

    def test_secret_redaction_in_output(self, capsys):
        """Test secrets are redacted in output."""
        with patch("voiceguard.core.logging.settings") as mock_settings:
            mock_settings.log_level = "INFO"
            mock_settings.log_format = "json"
            mock_settings.app_name = "TestApp"
            mock_settings.app_env = "test"

            setup_logging()
            logger = get_logger("test")

            logger.info("test", password="secret123")

            captured = capsys.readouterr()
            log_entry = json.loads(captured.out.strip())

            assert log_entry["password"] == "***REDACTED***"
