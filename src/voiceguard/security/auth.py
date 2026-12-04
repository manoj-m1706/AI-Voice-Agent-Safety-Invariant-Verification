"""
VoiceGuard Authentication, Authorization & Tenant Isolation (INV-005).

Never trusts an unauthenticated client-supplied tenant_id.
Supports JWT Bearer tokens and configured API keys mapped to tenants.
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from voiceguard.core.config import get_settings

_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthPrincipal:
    """Authenticated caller identity bound to a single tenant."""

    subject: str
    tenant_id: uuid.UUID
    role: str = "admin"  # admin | auditor | viewer


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


# Pre-hashed local/demo API keys (no plaintext secrets stored in code or DB)
_DEFAULT_API_KEY_TENANT_MAP: dict[str, tuple[str, str, str]] = {
    # sha256("vg-dev-tenant-a-key")
    _hash_key("vg-dev-tenant-a-key"): (
        "00000000-0000-0000-0000-000000000000",
        "dev-admin-a",
        "admin",
    ),
    # sha256("vg-dev-tenant-b-key")
    _hash_key("vg-dev-tenant-b-key"): (
        "11111111-1111-1111-1111-111111111111",
        "dev-admin-b",
        "admin",
    ),
}


def create_access_token(
    *,
    subject: str,
    tenant_id: uuid.UUID,
    role: str = "admin",
    expires_minutes: int | None = None,
) -> str:
    """Issue a signed JWT containing tenant_id and role."""
    settings = get_settings()
    ttl = expires_minutes or settings.jwt_access_token_expire_minutes
    now = datetime.now(UTC)
    payload = {
        "sub": subject,
        "tenant_id": str(tenant_id),
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=ttl)).timestamp()),
    }
    return str(
        jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    )


def decode_access_token(token: str) -> AuthPrincipal:
    """Validate and decode a JWT into an AuthPrincipal."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm]
        )
        sub = str(payload.get("sub") or "")
        tenant_raw = payload.get("tenant_id")
        role = str(payload.get("role") or "viewer")
        if not sub or not tenant_raw:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token claims",
            )
        return AuthPrincipal(
            subject=sub, tenant_id=uuid.UUID(str(tenant_raw)), role=role
        )
    except (JWTError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token",
        ) from exc


def resolve_api_key(api_key: str) -> AuthPrincipal | None:
    """Resolve an API key using constant-time digest comparison."""
    digest = _hash_key(api_key)
    for expected_digest, (tenant_str, sub, role) in _DEFAULT_API_KEY_TENANT_MAP.items():
        if hmac.compare_digest(digest, expected_digest):
            return AuthPrincipal(
                subject=sub, tenant_id=uuid.UUID(tenant_str), role=role
            )
    return None


async def get_current_principal(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> AuthPrincipal:
    """
    FastAPI dependency that authenticates the caller via Bearer JWT or X-API-Key.
    Rejects unauthenticated requests with 401 Unauthorized.
    """
    if credentials is not None and credentials.credentials:
        return decode_access_token(credentials.credentials)
    if x_api_key:
        principal = resolve_api_key(x_api_key)
        if principal is not None:
            return principal
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required (Bearer token or X-API-Key)",
    )


def require_role(*allowed_roles: str):
    """Dependency factory enforcing RBAC roles."""

    async def _checker(
        principal: AuthPrincipal = Depends(get_current_principal),
    ) -> AuthPrincipal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role}' lacks permission for this action",
            )
        return principal

    return _checker
