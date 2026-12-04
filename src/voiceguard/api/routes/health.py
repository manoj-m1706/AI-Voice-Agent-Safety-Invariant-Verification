"""
VoiceGuard Health Check Endpoints

Provides liveness and readiness probes for container orchestration.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from voiceguard.core.config import settings
from voiceguard.core.logging import get_logger
from voiceguard.db.session import get_db_session

logger = get_logger(__name__)

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Health check response model."""

    status: str
    service: str
    version: str
    environment: str


class ReadinessResponse(BaseModel):
    """Readiness check response model."""

    status: str
    service: str
    version: str
    environment: str
    checks: dict


@router.get(
    "/health",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness probe",
    description="Returns basic service health status. Used by container orchestrators to determine if the process is alive.",
)
async def health_check() -> HealthResponse:
    """
    Liveness probe endpoint.

    Returns 200 if the service process is running.
    Does not check external dependencies.
    """
    return HealthResponse(
        status="healthy",
        service=settings.app_name,
        version="0.1.0",
        environment=settings.app_env,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    status_code=status.HTTP_200_OK,
    summary="Readiness probe",
    description="Returns detailed service readiness including dependency checks. Used by container orchestrators to determine if the service can handle traffic.",
)
async def readiness_check(
    db_session: AsyncSession = Depends(get_db_session),
) -> ReadinessResponse:
    """
    Readiness probe endpoint.

    Checks all critical dependencies:
    - Database connectivity
    - Returns 200 if all checks pass, 503 if any critical dependency is unavailable.
    """
    checks = {}
    overall_ready = True

    # Database check
    try:
        await db_session.execute(text("SELECT 1"))
        checks["database"] = {"status": "ready", "details": "PostgreSQL connection OK"}
        logger.debug("voiceguard.health.database_check", status="ready")
    except Exception as e:
        checks["database"] = {"status": "not_ready", "details": str(e)}
        overall_ready = False
        logger.warning("voiceguard.health.database_check_failed", error=str(e))

    # Redis check (optional - don't fail readiness if Redis unavailable)
    try:
        import redis.asyncio as redis

        redis_client = redis.from_url(settings.redis_url)
        await redis_client.ping()
        await redis_client.close()
        checks["redis"] = {"status": "ready", "details": "Redis connection OK"}
        logger.debug("voiceguard.health.redis_check", status="ready")
    except Exception as e:
        checks["redis"] = {"status": "degraded", "details": str(e)}
        logger.warning("voiceguard.health.redis_check_failed", error=str(e))

    # MinIO check (optional)
    try:
        from minio import Minio

        minio_client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        # List buckets to verify connection
        list(minio_client.list_buckets())
        checks["minio"] = {"status": "ready", "details": "MinIO connection OK"}
        logger.debug("voiceguard.health.minio_check", status="ready")
    except Exception as e:
        checks["minio"] = {"status": "degraded", "details": str(e)}
        logger.warning("voiceguard.health.minio_check_failed", error=str(e))

    if not overall_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=ReadinessResponse(
                status="not_ready",
                service=settings.app_name,
                version="0.1.0",
                environment=settings.app_env,
                checks=checks,
            ).model_dump(),
        )

    return ReadinessResponse(
        status="ready",
        service=settings.app_name,
        version="0.1.0",
        environment=settings.app_env,
        checks=checks,
    )
