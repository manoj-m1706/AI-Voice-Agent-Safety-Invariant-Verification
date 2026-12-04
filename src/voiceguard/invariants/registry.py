"""
VoiceGuard Extensible Invariant Registry.

Manages invariant definitions, versioning, enable/disable state,
and evaluator function bindings.
"""

from __future__ import annotations

from dataclasses import dataclass

from voiceguard.ingestion.normalizer import NormalizedCall
from voiceguard.invariants.models import (
    InvariantCategory,
    InvariantDefinition,
    InvariantViolation,
    RuleEvaluatorFn,
)
from voiceguard.invariants.rules.builtin import BUILTIN_INVARIANTS


@dataclass
class RegisteredInvariant:
    """Pairs an InvariantDefinition with its pure evaluator function."""

    definition: InvariantDefinition
    evaluator: RuleEvaluatorFn


class InvariantRegistry:
    """Extensible registry of safety, behavioral, and operational invariants."""

    def __init__(self) -> None:
        self._invariants: dict[str, RegisteredInvariant] = {}

    def register(
        self, definition: InvariantDefinition, evaluator: RuleEvaluatorFn
    ) -> None:
        """Register or update an invariant definition and its evaluator."""
        self._invariants[definition.id] = RegisteredInvariant(
            definition=definition,
            evaluator=evaluator,
        )

    def get(self, invariant_id: str) -> RegisteredInvariant | None:
        return self._invariants.get(invariant_id)

    def list_definitions(
        self,
        *,
        category: InvariantCategory | None = None,
        enabled_only: bool = False,
    ) -> list[InvariantDefinition]:
        items = [reg.definition for reg in self._invariants.values()]
        if category is not None:
            items = [d for d in items if d.category == category]
        if enabled_only:
            items = [d for d in items if d.enabled]
        return items

    def set_enabled(self, invariant_id: str, enabled: bool) -> InvariantDefinition | None:
        reg = self._invariants.get(invariant_id)
        if reg is None:
            return None
        reg.definition = reg.definition.model_copy(update={"enabled": enabled})
        return reg.definition

    def applicable_for_call(self, call: NormalizedCall) -> list[RegisteredInvariant]:
        """Return enabled invariants applicable to the given call."""
        requested = set(call.applicable_invariants)
        result: list[RegisteredInvariant] = []
        for reg in self._invariants.values():
            if not reg.definition.enabled:
                continue
            if requested and reg.definition.id not in requested:
                continue
            result.append(reg)
        return result


def create_default_registry() -> InvariantRegistry:
    """Create a registry pre-populated with all built-in deterministic invariants."""
    registry = InvariantRegistry()
    for defn, fn in BUILTIN_INVARIANTS:
        registry.register(defn, fn)  # type: ignore[arg-type]
    return registry
