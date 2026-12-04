"""
VoiceGuard Configuration Module

Centralized configuration management using pydantic-settings.
All settings loaded from environment variables with .env file support.
"""

from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "VoiceGuard"
    app_env: str = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_workers: int = 1

    # API
    api_prefix: str = "/api/v1"
    api_cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:8080"]
    )
    api_rate_limit: int = 1000

    # Database (PostgreSQL or local SQLite)
    database_backend: str = "postgresql"
    sqlite_path: str = "./data/voiceguard.db"
    database_host: str = "localhost"
    database_port: int = 5432
    database_user: str = "voiceguard"
    database_password: str = "changeme"
    database_name: str = "voiceguard"
    database_pool_size: int = 20
    database_max_overflow: int = 10
    database_pool_timeout: int = 30
    database_pool_recycle: int = 3600

    @property
    def database_url(self) -> str:
        """Construct async database connection URL."""
        if self.database_backend == "sqlite":
            return f"sqlite:///{self.sqlite_path}"
        return (
            f"postgresql+asyncpg://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )

    @property
    def database_url_sync(self) -> str:
        """Construct sync database connection URL for Alembic / SQLite."""
        if self.database_backend == "sqlite":
            return f"sqlite:///{self.sqlite_path}"
        return (
            f"postgresql://{self.database_user}:{self.database_password}"
            f"@{self.database_host}:{self.database_port}/{self.database_name}"
        )

    # Redis (Cache & Queue)
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str | None = None
    redis_db: int = 0
    redis_max_connections: int = 50
    redis_socket_timeout: int = 5
    redis_socket_connect_timeout: int = 5

    @property
    def redis_url(self) -> str:
        """Construct Redis connection URL."""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"

    # MinIO (Object Storage)
    minio_endpoint: str = "localhost:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_secure: bool = False
    minio_bucket_audio: str = "voiceguard-audio"
    minio_bucket_reports: str = "voiceguard-reports"
    minio_bucket_models: str = "voiceguard-models"
    minio_bucket_exports: str = "voiceguard-exports"

    # Security
    jwt_secret_key: str = "your-super-secret-jwt-key-change-in-production-min-32-chars"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 30
    jwt_refresh_token_expire_days: int = 7
    bcrypt_rounds: int = 12

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT secret key must be at least 32 characters")
        return v

    # Multi-Tenant
    default_tenant_id: str = "00000000-0000-0000-0000-000000000000"
    tenant_isolation_strict: bool = True

    # Processing Pipeline
    worker_concurrency: int = 4
    worker_prefetch_count: int = 10
    worker_max_retries: int = 3
    worker_retry_delay: int = 60
    worker_timeout: int = 300

    # ASR (Whisper.cpp)
    whisper_model: str = "base.en"
    whisper_model_path: str = "./models/whisper"
    whisper_device: str = "cpu"
    whisper_threads: int = 4
    whisper_language: str = "en"

    # Diarization (pyannote.audio)
    diarization_enabled: bool = True
    diarization_model: str = "pyannote/speaker-diarization-3.1"
    diarization_auth_token: str | None = None
    diarization_device: str = "cpu"
    vad_fallback_enabled: bool = True

    # PII Detection
    pii_detection_enabled: bool = True
    pii_entities: list[str] = Field(
        default_factory=lambda: [
            "PERSON",
            "EMAIL",
            "PHONE",
            "SSN",
            "CREDIT_CARD",
            "ADDRESS",
            "DATE",
            "LOCATION",
        ]
    )
    pii_confidence_threshold: float = 0.85

    # Policy Evaluation
    policy_version: str = "1.0"
    policy_cache_ttl: int = 300
    evaluation_timeout_ms: int = 500
    max_violations_per_call: int = 100

    # AI Augmentation (Optional: local Ollama with optional Groq fallback)
    ai_augmentation_enabled: bool = False
    ai_provider: str = "auto"  # auto | ollama | groq
    ai_model: str = "llama3.1:8b"
    ai_base_url: str = "http://localhost:11434"
    ai_api_key: str | None = None
    ai_groq_base_url: str = "https://api.groq.com/openai/v1"
    ai_groq_model: str = "llama-3.1-8b-instant"
    ai_confidence_threshold: float = 0.8
    ai_timeout: int = 30

    # Observability
    log_level: str = "INFO"
    log_format: str = "json"
    otel_enabled: bool = False
    otel_endpoint: str = "http://localhost:4317"
    metrics_enabled: bool = True
    metrics_port: int = 9090

    # Report Generation
    report_template_dir: str = "./templates"
    report_output_dir: str = "./reports"
    report_generation_timeout: int = 60

    # Feature Flags
    feature_real_time_streaming: bool = False
    feature_batch_processing: bool = True
    feature_ai_augmentation: bool = False
    feature_multi_language: bool = False


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance."""
    return Settings()


# Export commonly used settings
settings = get_settings()
