"""
VoiceGuard Optional Local Ollama Integration.

Provides a lightweight, timeout-bounded HTTP client for local Ollama inference.
Never makes paid external API calls and degrades gracefully when unavailable.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from voiceguard.core.logging import get_logger

logger = get_logger(__name__)


class OllamaClient:
    """Optional local Ollama REST API client."""

    def __init__(
        self,
        *,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.1:8b",
        timeout_seconds: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def is_available(self) -> bool:
        """Check if local Ollama server is reachable."""
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """
        Call local Ollama /api/generate requesting structured JSON output.
        Raises on network error, timeout, or invalid JSON.
        """
        payload = {
            "model": self.model,
            "prompt": f"{system_prompt}\n\n{user_prompt}",
            "format": "json",
            "stream": False,
            "options": {"temperature": 0.0},
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(f"{self.base_url}/api/generate", json=payload)
            resp.raise_for_status()
            body = resp.json()
            raw_text = body.get("response", "")
            parsed = json.loads(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Ollama response JSON must be an object")
            return parsed
