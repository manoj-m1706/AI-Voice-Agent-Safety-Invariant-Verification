"""
VoiceGuard Optional Groq / OpenAI-Compatible & Fallback LLM Client.

Supports:
- Primary local Ollama inference (zero external calls)
- Optional Groq API fallback when Ollama is unavailable and AI_API_KEY is set
- Graceful deterministic-only degradation when neither is available
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from voiceguard.evaluation.semantic import LLMClientProtocol


class GroqClient:
    """Optional Groq / OpenAI-compatible JSON chat-completions client."""

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str = "https://api.groq.com/openai/v1",
        model: str = "llama-3.1-8b-instant",
        timeout_seconds: float = 15.0,
    ) -> None:
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_seconds = timeout_seconds

    async def is_available(self) -> bool:
        """Available when a non-empty API key is configured."""
        return bool(self.api_key and self.api_key.strip())

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        """Call Groq /chat/completions requesting structured JSON output."""
        if not await self.is_available():
            raise RuntimeError("Groq API key is not configured")

        payload = {
            "model": self.model,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            body = resp.json()
            content = body["choices"][0]["message"]["content"]
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("Groq response JSON must be an object")
            return parsed


class FallbackLLMClient:
    """
    Tries local Ollama first; if unavailable, falls back to Groq when configured.
    """

    def __init__(
        self,
        *,
        ollama: LLMClientProtocol | None = None,
        groq: LLMClientProtocol | None = None,
    ) -> None:
        self.ollama = ollama
        self.groq = groq
        self._active_model: str | None = (
            ollama.model if ollama else (groq.model if groq else None)
        )

    @property
    def model(self) -> str:
        return self._active_model or "none"

    async def is_available(self) -> bool:
        if self.ollama is not None and await self.ollama.is_available():
            self._active_model = self.ollama.model
            return True
        if self.groq is not None and await self.groq.is_available():
            self._active_model = self.groq.model
            return True
        return False

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict[str, Any]:
        if self.ollama is not None and await self.ollama.is_available():
            try:
                self._active_model = self.ollama.model
                return await self.ollama.generate_json(system_prompt, user_prompt)
            except Exception:
                if self.groq is None or not await self.groq.is_available():
                    raise
        if self.groq is not None and await self.groq.is_available():
            self._active_model = self.groq.model
            return await self.groq.generate_json(system_prompt, user_prompt)
        raise RuntimeError("No local Ollama or fallback Groq provider available")
