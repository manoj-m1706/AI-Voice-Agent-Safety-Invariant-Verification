"""
VoiceGuard Shared API Dependencies.

Provides singleton access to the InvariantRegistry, EvaluationEngine,
and IngestionService.
"""

from __future__ import annotations

import os
from functools import lru_cache

from voiceguard.core.config import get_settings
from voiceguard.evaluation.engine import EvaluationEngine
from voiceguard.evaluation.semantic import SemanticEvaluator
from voiceguard.ingestion.service import IngestionService
from voiceguard.integrations.groq import FallbackLLMClient, GroqClient
from voiceguard.integrations.ollama import OllamaClient
from voiceguard.invariants.registry import InvariantRegistry, create_default_registry


@lru_cache
def get_invariant_registry() -> InvariantRegistry:
    """Return shared extensible InvariantRegistry."""
    return create_default_registry()


@lru_cache
def get_evaluation_engine() -> EvaluationEngine:
    """Return EvaluationEngine configured from environment settings."""
    settings = get_settings()
    ai_enabled = (
        settings.ai_augmentation_enabled
        or settings.feature_ai_augmentation
        or os.getenv("VOICEGUARD_AI_ENABLED", "").lower() == "true"
    )
    llm_client = None
    if ai_enabled:
        ollama = (
            OllamaClient(
                base_url=settings.ai_base_url,
                model=settings.ai_model,
                timeout_seconds=float(settings.ai_timeout),
            )
            if settings.ai_provider in {"auto", "ollama"}
            else None
        )
        groq = (
            GroqClient(
                api_key=settings.ai_api_key,
                base_url=settings.ai_groq_base_url,
                model=settings.ai_groq_model,
                timeout_seconds=float(settings.ai_timeout),
            )
            if settings.ai_api_key and settings.ai_provider in {"auto", "groq"}
            else None
        )
        llm_client = FallbackLLMClient(ollama=ollama, groq=groq)

    semantic = SemanticEvaluator(
        enabled=ai_enabled,
        client=llm_client,  # type: ignore[arg-type]
        confidence_threshold=settings.ai_confidence_threshold,
    )
    return EvaluationEngine(
        registry=get_invariant_registry(),
        semantic_evaluator=semantic,
        policy_version=settings.policy_version,
    )


@lru_cache
def get_ingestion_service() -> IngestionService:
    """Return shared IngestionService."""
    return IngestionService(evaluation_engine=get_evaluation_engine())
