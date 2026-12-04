"""
VoiceGuard Pytest Configuration and Fixtures

Shared fixtures for unit and integration tests.
"""

import os
import sys
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

# Set test environment variables BEFORE importing voiceguard.core.config
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("APP_DEBUG", "true")
os.environ.setdefault("DATABASE_BACKEND", "postgresql")
os.environ.setdefault("DATABASE_HOST", "localhost")
os.environ.setdefault("DATABASE_PORT", "5432")
os.environ.setdefault("DATABASE_USER", "test")
os.environ.setdefault("DATABASE_PASSWORD", "test")
os.environ.setdefault("DATABASE_NAME", "test")
os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-for-testing-purposes-only-32-chars")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("REDIS_PORT", "6379")
os.environ.setdefault("MINIO_ENDPOINT", "localhost:9000")
os.environ.setdefault("MINIO_ACCESS_KEY", "minioadmin")
os.environ.setdefault("MINIO_SECRET_KEY", "minioadmin")

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from voiceguard.core.config import Settings, get_settings
from voiceguard.core.logging import setup_logging
from voiceguard.db.session import Base, DatabaseManager, get_db_session


@pytest.fixture(scope="session", autouse=True)
def setup_test_logging() -> None:
    """Configure logging for tests."""
    setup_logging()


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    """Provide test settings instance."""
    # Clear the lru_cache to get fresh settings with test env vars
    get_settings.cache_clear()
    return get_settings()


@pytest.fixture(scope="function")
def mock_db_session() -> AsyncMock:
    """Provide a mock database session for unit tests."""
    session = AsyncMock(spec=AsyncSession)
    session.execute = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=None)
    return session


@pytest.fixture(scope="function")
def mock_db_manager(mock_db_session: AsyncMock) -> MagicMock:
    """Provide a mock database manager."""
    manager = MagicMock(spec=DatabaseManager)
    manager.session.return_value.__aenter__ = AsyncMock(return_value=mock_db_session)
    manager.session.return_value.__aexit__ = AsyncMock(return_value=None)
    manager.health_check = AsyncMock(return_value=True)
    manager.close = AsyncMock()
    return manager


@pytest.fixture(scope="function")
def test_app(mock_db_manager: MagicMock) -> FastAPI:
    """Create a test FastAPI application with mocked dependencies."""
    from voiceguard.main import app

    # Override the database dependency
    async def override_get_db_session() -> AsyncGenerator[AsyncMock, None]:
        yield mock_db_manager.session.return_value.__aenter__.return_value

    app.dependency_overrides[get_db_session] = override_get_db_session
    yield app
    app.dependency_overrides.clear()


@pytest.fixture(scope="function")
def client(test_app) -> TestClient:
    """Provide a synchronous test client."""
    return TestClient(test_app)


@pytest.fixture(scope="function")
async def async_client(test_app) -> AsyncGenerator[AsyncClient, None]:
    """Provide an asynchronous test client."""
    async with AsyncClient(app=test_app, base_url="http://test") as ac:
        yield ac


# Database integration test fixtures (require running PostgreSQL)
@pytest.fixture(scope="session")
def db_engine(test_settings: Settings):
    """Create a test database engine."""
    # Use a test-specific database URL
    test_db_url = (
        f"postgresql+asyncpg://{test_settings.database_user}:{test_settings.database_password}"
        f"@{test_settings.database_host}:{test_settings.database_port}/{test_settings.database_name}_test"
    )
    engine = create_async_engine(test_db_url, poolclass=NullPool, echo=False)
    yield engine
    # Cleanup handled by session fixture


@pytest.fixture(scope="function")
async def db_session(db_engine) -> AsyncGenerator[AsyncSession, None]:
    """Create a test database session with transaction rollback."""
    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async_session_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )

    async with async_session_factory() as session:
        yield session

    async with db_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# Utility fixtures
@pytest.fixture
def sample_tenant_data() -> dict:
    """Sample tenant data for tests."""
    return {
        "name": "Test Tenant",
        "slug": "test-tenant",
        "is_active": True,
        "retention_days": 2555,
    }


@pytest.fixture
def sample_call_data() -> dict:
    """Sample call data for tests."""
    return {
        "tenant_id": "00000000-0000-0000-0000-000000000000",
        "agent_id": "00000000-0000-0000-0000-000000000001",
        "caller_id": "+15551234567",
        "idempotency_key": "00000000-0000-0000-0000-000000000002",
        "status": "pending",
        "audio_format": "wav",
        "audio_size_bytes": 1024000,
        "audio_sha256": "a" * 64,
        "audio_object_key": "calls/test/audio.wav",
    }


@pytest.fixture
def sample_policy_data() -> dict:
    """Sample policy data for tests."""
    return {
        "tenant_id": "00000000-0000-0000-0000-000000000000",
        "version": "1.0",
        "name": "Test Policy",
        "description": "Test policy for unit tests",
        "rules": {"pii_detection": {"enabled": True}},
        "is_active": True,
    }
