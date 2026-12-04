"""
VoiceGuard FastAPI Application Entry Point

Main application factory with lifespan management, middleware, and routing.
"""

import contextlib
from collections.abc import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse

from voiceguard.api.routes import (
    analytics_router,
    auth_router,
    calls_router,
    health_router,
    invariants_router,
)
from voiceguard.core.config import settings
from voiceguard.core.logging import get_logger, setup_logging
from voiceguard.db.session import db_manager

# Initialize structured logging
setup_logging()
logger = get_logger(__name__)


@contextlib.asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager for startup and shutdown."""
    # Startup
    logger.info("voiceguard.startup", app_name=settings.app_name, env=settings.app_env)

    # Initialize database connections and tables
    try:
        await db_manager.init_db()
        await db_manager.health_check()
        logger.info("voiceguard.database.connected")
    except Exception as e:
        logger.error("voiceguard.database.connection_failed", error=str(e))
        # Don't raise - allow app to start for health checks

    yield

    # Shutdown
    logger.info("voiceguard.shutdown")
    await db_manager.close()
    logger.info("voiceguard.database.closed")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="AI Voice Agent Safety and Invariant Verification Platform",
        docs_url="/docs" if settings.app_debug else None,
        redoc_url="/redoc" if settings.app_debug else None,
        openapi_url="/openapi.json" if settings.app_debug else None,
        lifespan=lifespan,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # GZip compression
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    # Include API routes (mount health at root for Docker HEALTHCHECK + /api/v1)
    app.include_router(health_router)
    app.include_router(health_router, prefix=settings.api_prefix)
    app.include_router(auth_router, prefix=settings.api_prefix)
    app.include_router(calls_router, prefix=settings.api_prefix)
    app.include_router(invariants_router, prefix=settings.api_prefix)
    app.include_router(analytics_router, prefix=settings.api_prefix)

    # Global exception handler
    @app.exception_handler(Exception)
    async def global_exception_handler(request, exc):
        logger.exception(
            "voiceguard.unhandled_exception",
            path=request.url.path,
            method=request.method,
            error=str(exc),
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"},
        )

    return app


# Create the application instance
app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "voiceguard.main:app",
        host=settings.app_host,
        port=settings.app_port,
        workers=settings.app_workers,
        reload=settings.app_debug,
    )
