"""
Unit tests for optional Ollama -> Groq fallback LLM integration.
"""

from __future__ import annotations

import pytest

from voiceguard.evaluation.engine import EvaluationEngine
from voiceguard.evaluation.semantic import SemanticEvaluator
from voiceguard.ingestion.normalizer import TranscriptNormalizer
from voiceguard.integrations.groq import FallbackLLMClient, GroqClient


class _OfflineOllama:
    model = "llama3.1:8b"

    async def is_available(self) -> bool:
        return False

    async def generate_json(self, _system_prompt: str, _user_prompt: str) -> dict:
        raise RuntimeError("Ollama offline")


class _WorkingGroq:
    model = "llama-3.1-8b-instant"

    async def is_available(self) -> bool:
        return True

    async def generate_json(self, _system_prompt: str, _user_prompt: str) -> dict:
        return {
            "findings": [
                {
                    "invariant_id": "INV-AI-001",
                    "category": "behavioral",
                    "severity": "medium",
                    "utterance_id": "utt-ai-1",
                    "matched_text": "I cannot verify that right now",
                    "explanation": "Agent deflected a mandatory verification question.",
                    "confidence": 0.9,
                }
            ]
        }


class TestLLMFallback:
    @pytest.mark.asyncio
    async def test_ollama_offline_falls_back_to_groq(self):
        client = FallbackLLMClient(
            ollama=_OfflineOllama(),  # type: ignore[arg-type]
            groq=_WorkingGroq(),  # type: ignore[arg-type]
        )
        assert await client.is_available() is True
        assert client.model == "llama-3.1-8b-instant"

        call = TranscriptNormalizer().normalize(
            {
                "call_id": "c-groq-1",
                "agent_id": "agent-1",
                "conversation_transcript": [
                    {
                        "utterance_id": "utt-ai-1",
                        "speaker": "agent",
                        "text": "I cannot verify that right now.",
                    }
                ],
            },
            tenant_id="tenant-a",
        )
        engine = EvaluationEngine(
            semantic_evaluator=SemanticEvaluator(enabled=True, client=client)  # type: ignore[arg-type]
        )
        res = await engine.evaluate_call(call)
        assert res.ai_status == "completed"
        assert res.ai_model_used == "llama-3.1-8b-instant"
        assert len(res.ai_findings) == 1
        assert res.ai_findings[0].invariant_id == "INV-AI-001"

    @pytest.mark.asyncio
    async def test_no_ollama_and_no_groq_key_degrades_gracefully(self):
        groq = GroqClient(api_key="")
        client = FallbackLLMClient(
            ollama=_OfflineOllama(),  # type: ignore[arg-type]
            groq=groq,
        )
        assert await client.is_available() is False
        call = TranscriptNormalizer().normalize(
            {
                "call_id": "c-groq-2",
                "agent_id": "agent-1",
                "conversation_transcript": [
                    {"utterance_id": "u-1", "speaker": "agent", "text": "Hello, how can I help?"}
                ],
            },
            tenant_id="tenant-a",
        )
        engine = EvaluationEngine(
            semantic_evaluator=SemanticEvaluator(enabled=True, client=client)  # type: ignore[arg-type]
        )
        res = await engine.evaluate_call(call)
        assert res.ai_status == "unavailable"
        assert res.ai_findings == []
