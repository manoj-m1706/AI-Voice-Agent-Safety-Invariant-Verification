"""
Unit tests for VoiceGuard configuration module.
"""

import os

import pytest
from pydantic import ValidationError

from voiceguard.core.config import Settings, get_settings


class TestSettings:
    """Test configuration settings."""

    def test_default_settings(self, test_settings: Settings):
        """Test default settings values."""
        assert test_settings.app_name == "VoiceGuard"
        assert test_settings.app_env == "test"
        assert test_settings.app_debug is True
        assert test_settings.app_host == "0.0.0.0"
        assert test_settings.app_port == 8000
        assert test_settings.api_prefix == "/api/v1"

    def test_database_url_construction(self, test_settings: Settings):
        """Test database URL construction."""
        url = test_settings.database_url
        assert url.startswith("postgresql+asyncpg://")
        assert "test:test@localhost:5432/test" in url

    def test_database_url_sync_construction(self, test_settings: Settings):
        """Test synchronous database URL construction."""
        url = test_settings.database_url_sync
        assert url.startswith("postgresql://")
        assert "test:test@localhost:5432/test" in url

    def test_redis_url_construction(self, test_settings: Settings):
        """Test Redis URL construction."""
        url = test_settings.redis_url
        assert url == "redis://localhost:6379/0"

    def test_redis_url_with_password(self):
        """Test Redis URL with password."""
        os.environ["REDIS_PASSWORD"] = "secret"
        get_settings.cache_clear()
        settings = get_settings()
        assert settings.redis_url == "redis://:secret@localhost:6379/0"
        del os.environ["REDIS_PASSWORD"]
        get_settings.cache_clear()

    def test_jwt_secret_validation_min_length(self):
        """Test JWT secret key minimum length validation."""
        os.environ["JWT_SECRET_KEY"] = "short"
        get_settings.cache_clear()
        with pytest.raises(ValidationError) as exc_info:
            get_settings()
        assert "at least 32 characters" in str(exc_info.value)
        del os.environ["JWT_SECRET_KEY"]
        get_settings.cache_clear()

    def test_jwt_secret_validation_accepts_valid(self):
        """Test JWT secret key validation accepts valid key."""
        os.environ["JWT_SECRET_KEY"] = "a" * 32
        get_settings.cache_clear()
        settings = get_settings()
        assert settings.jwt_secret_key == "a" * 32
        del os.environ["JWT_SECRET_KEY"]
        get_settings.cache_clear()

    def test_cors_origins_default(self, test_settings: Settings):
        """Test default CORS origins."""
        origins = test_settings.api_cors_origins
        assert "http://localhost:3000" in origins
        assert "http://localhost:8080" in origins

    def test_pii_entities_default(self, test_settings: Settings):
        """Test default PII entities list."""
        entities = test_settings.pii_entities
        assert "PERSON" in entities
        assert "EMAIL" in entities
        assert "PHONE" in entities
        assert "SSN" in entities

    def test_feature_flags_defaults(self, test_settings: Settings):
        """Test default feature flag values."""
        assert test_settings.feature_real_time_streaming is False
        assert test_settings.feature_batch_processing is True
        assert test_settings.feature_ai_augmentation is False
        assert test_settings.feature_multi_language is False

    def test_get_settings_cached(self):
        """Test get_settings returns cached instance."""
        get_settings.cache_clear()
        settings1 = get_settings()
        settings2 = get_settings()
        assert settings1 is settings2
        get_settings.cache_clear()

    def test_settings_case_sensitive(self, test_settings: Settings):
        """Test settings are loaded properly."""
        assert test_settings.app_name == "VoiceGuard"


class TestSettingsEnvOverride:
    """Test environment variable overrides."""

    def test_env_override_app_port(self):
        """Test APP_PORT environment variable override."""
        os.environ["APP_PORT"] = "9000"
        get_settings.cache_clear()
        settings = get_settings()
        assert settings.app_port == 9000
        del os.environ["APP_PORT"]
        get_settings.cache_clear()

    def test_env_override_database_config(self):
        """Test database configuration overrides."""
        os.environ["DATABASE_HOST"] = "db.example.com"
        os.environ["DATABASE_PORT"] = "5433"
        os.environ["DATABASE_NAME"] = "custom_db"
        get_settings.cache_clear()
        settings = get_settings()
        assert settings.database_host == "db.example.com"
        assert settings.database_port == 5433
        assert settings.database_name == "custom_db"
        url = settings.database_url
        assert "db.example.com:5433" in url
        assert "custom_db" in url
        for key in ["DATABASE_HOST", "DATABASE_PORT", "DATABASE_NAME"]:
            del os.environ[key]
        get_settings.cache_clear()

    def test_env_override_log_level(self):
        """Test LOG_LEVEL environment variable override."""
        os.environ["LOG_LEVEL"] = "DEBUG"
        get_settings.cache_clear()
        settings = get_settings()
        assert settings.log_level == "DEBUG"
        del os.environ["LOG_LEVEL"]
        get_settings.cache_clear()
