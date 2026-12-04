"""
VoiceGuard API Routes Package
"""

from voiceguard.api.routes.analytics import router as analytics_router
from voiceguard.api.routes.auth import router as auth_router
from voiceguard.api.routes.calls import router as calls_router
from voiceguard.api.routes.health import router as health_router
from voiceguard.api.routes.invariants import router as invariants_router

__all__ = [
    "analytics_router",
    "auth_router",
    "calls_router",
    "health_router",
    "invariants_router",
]
