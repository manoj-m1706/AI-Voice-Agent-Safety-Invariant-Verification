"""
VoiceGuard - AI Voice Agent Safety and Invariant Verification Platform

A comprehensive platform for verifying safety invariants in AI voice agent conversations.
"""

__version__ = "0.1.0"
__author__ = "VoiceGuard Team"
__email__ = "team@voiceguard.local"

from voiceguard.core.config import get_settings, settings
from voiceguard.core.logging import (
    bind_request_context,
    clear_request_context,
    get_logger,
    setup_logging,
)

__all__ = [
    "settings",
    "get_settings",
    "setup_logging",
    "get_logger",
    "bind_request_context",
    "clear_request_context",
]
