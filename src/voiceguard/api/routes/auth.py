"""
VoiceGuard Authentication Routes.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from voiceguard.security.auth import create_access_token, resolve_api_key

router = APIRouter(prefix="/auth", tags=["auth"])


class TokenRequest(BaseModel):
    api_key: str = Field(..., min_length=8)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    tenant_id: str
    role: str


@router.post("/token", response_model=TokenResponse)
async def issue_token(body: TokenRequest) -> TokenResponse:
    """Exchange a valid API key for a tenant-scoped JWT Bearer token."""
    principal = resolve_api_key(body.api_key)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
    token = create_access_token(
        subject=principal.subject,
        tenant_id=principal.tenant_id,
        role=principal.role,
    )
    return TokenResponse(
        access_token=token,
        tenant_id=str(principal.tenant_id),
        role=principal.role,
    )
