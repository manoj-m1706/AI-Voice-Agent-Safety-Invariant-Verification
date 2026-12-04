"""
VoiceGuard Database Session Management

Supports both async PostgreSQL (production) and local SQLite (development/testing)
through a unified async session interface.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import NullPool

from voiceguard.core.config import get_settings


class Base(DeclarativeBase):
    """Base class for all database models."""

    pass


class AsyncSQLiteSessionAdapter:
    """Async-compatible adapter around a synchronous SQLAlchemy Session for local SQLite."""

    def __init__(self, sync_session: Session) -> None:
        self._session = sync_session

    async def execute(self, statement: Any, params: Any = None, **kwargs: Any) -> Any:
        if params is not None:
            return self._session.execute(statement, params, **kwargs)
        return self._session.execute(statement, **kwargs)

    async def scalar(self, statement: Any, params: Any = None, **kwargs: Any) -> Any:
        if params is not None:
            return self._session.scalar(statement, params, **kwargs)
        return self._session.scalar(statement, **kwargs)

    def add(self, instance: Any) -> None:
        self._session.add(instance)

    def add_all(self, instances: list[Any]) -> None:
        self._session.add_all(instances)

    async def flush(self) -> None:
        self._session.flush()

    async def commit(self) -> None:
        self._session.commit()

    async def rollback(self) -> None:
        self._session.rollback()

    async def refresh(self, instance: Any) -> None:
        self._session.refresh(instance)

    async def get(self, entity: Any, ident: Any) -> Any:
        return self._session.get(entity, ident)

    async def close(self) -> None:
        self._session.close()


class DatabaseManager:
    """Manages database connections and sessions for PostgreSQL and SQLite."""

    def __init__(self) -> None:
        self._async_engine: AsyncEngine | None = None
        self._async_session_factory: async_sessionmaker[AsyncSession] | None = None
        self._sync_sqlite_engine: Engine | None = None
        self._sync_sqlite_factory: sessionmaker[Session] | None = None

    @property
    def is_sqlite(self) -> bool:
        settings = get_settings()
        return settings.database_backend == "sqlite" or settings.database_url.startswith("sqlite")

    @property
    def sync_sqlite_engine(self) -> Engine:
        """Get or create sync SQLite engine with WAL mode and foreign keys enabled."""
        if self._sync_sqlite_engine is None:
            settings = get_settings()
            url = settings.database_url_sync
            if url.startswith("sqlite:///") and ":memory:" not in url:
                db_path = Path(url.removeprefix("sqlite:///"))
                db_path.parent.mkdir(parents=True, exist_ok=True)
            self._sync_sqlite_engine = create_engine(
                url,
                connect_args={"check_same_thread": False},
                echo=False,
            )

            @event.listens_for(self._sync_sqlite_engine, "connect")
            def set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.close()

        return self._sync_sqlite_engine

    @property
    def sync_sqlite_factory(self) -> sessionmaker[Session]:
        if self._sync_sqlite_factory is None:
            self._sync_sqlite_factory = sessionmaker(
                bind=self.sync_sqlite_engine,
                expire_on_commit=False,
                autoflush=False,
                autocommit=False,
            )
        return self._sync_sqlite_factory

    @property
    def async_engine(self) -> AsyncEngine:
        """Get or create async PostgreSQL engine."""
        if self._async_engine is None:
            settings = get_settings()
            self._async_engine = create_async_engine(
                settings.database_url,
                pool_size=settings.database_pool_size,
                max_overflow=settings.database_max_overflow,
                pool_timeout=settings.database_pool_timeout,
                pool_recycle=settings.database_pool_recycle,
                pool_pre_ping=True,
                echo=settings.app_debug,
            )
        return self._async_engine

    @property
    def async_session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Get or create async PostgreSQL session factory."""
        if self._async_session_factory is None:
            self._async_session_factory = async_sessionmaker(
                bind=self.async_engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autoflush=False,
                autocommit=False,
            )
        return self._async_session_factory

    async def init_db(self) -> None:
        """Create database tables if they do not exist."""
        if self.is_sqlite:
            Base.metadata.create_all(bind=self.sync_sqlite_engine)
        else:
            async with self.async_engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

    @asynccontextmanager
    async def session(self) -> AsyncGenerator[AsyncSession | AsyncSQLiteSessionAdapter, None]:
        """Get a database session with automatic commit/rollback."""
        if self.is_sqlite:
            sync_sess = self.sync_sqlite_factory()
            adapter = AsyncSQLiteSessionAdapter(sync_sess)
            try:
                yield adapter
                await adapter.commit()
            except Exception:
                await adapter.rollback()
                raise
            finally:
                await adapter.close()
        else:
            async with self.async_session_factory() as session:
                try:
                    yield session
                    await session.commit()
                except Exception:
                    await session.rollback()
                    raise
                finally:
                    await session.close()

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[AsyncSession | AsyncSQLiteSessionAdapter, None]:
        """Get a database session with explicit transaction control."""
        async with self.session() as session:
            yield session

    async def close(self) -> None:
        """Close database connections."""
        if self._async_engine:
            await self._async_engine.dispose()
            self._async_engine = None
            self._async_session_factory = None
        if self._sync_sqlite_engine:
            self._sync_sqlite_engine.dispose()
            self._sync_sqlite_engine = None
            self._sync_sqlite_factory = None

    async def health_check(self) -> bool:
        """Check database connectivity."""
        try:
            async with self.session() as session:
                await session.execute(text("SELECT 1"))
            return True
        except Exception:
            return False


# Global database manager instance
db_manager = DatabaseManager()


async def get_db_session() -> AsyncGenerator[AsyncSession | AsyncSQLiteSessionAdapter, None]:
    """FastAPI dependency for database sessions."""
    async with db_manager.session() as session:
        yield session


async def get_db_transaction() -> AsyncGenerator[AsyncSession | AsyncSQLiteSessionAdapter, None]:
    """FastAPI dependency for database transactions."""
    async with db_manager.transaction() as session:
        yield session


def get_sync_engine() -> Engine:
    """Create sync engine for Alembic or local scripts."""
    settings = get_settings()
    return create_engine(
        settings.database_url_sync,
        poolclass=NullPool,
        echo=settings.app_debug,
    )
