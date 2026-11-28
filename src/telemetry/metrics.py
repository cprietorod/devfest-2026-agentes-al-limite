"""Cálculo de costos estimados en USD a partir de usage_metadata."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from config import ModelPrice


@dataclass(frozen=True, slots=True)
class TokenUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    thoughts_tokens: int = 0

    @classmethod
    def from_metadata(cls, usage: Any) -> TokenUsage:
        if usage is None:
            return cls()
        if isinstance(usage, dict):
            prompt = int(usage.get("prompt_token_count") or 0)
            candidates = int(usage.get("candidates_token_count") or 0)
            thoughts = int(usage.get("thoughts_token_count") or 0)
        else:
            prompt = int(getattr(usage, "prompt_token_count", 0) or 0)
            candidates = int(getattr(usage, "candidates_token_count", 0) or 0)
            thoughts = int(getattr(usage, "thoughts_token_count", 0) or 0)
        return cls(
            input_tokens=max(0, prompt),
            output_tokens=max(0, candidates),
            thoughts_tokens=max(0, thoughts),
        )


def estimate_cost_usd(usage: Any, price: ModelPrice) -> float:
    """Calcula el costo en USD; los tokens de pensamiento se cobran como salida."""
    parsed = usage if isinstance(usage, TokenUsage) else TokenUsage.from_metadata(usage)
    billable_output = parsed.output_tokens + parsed.thoughts_tokens
    cost = (
        parsed.input_tokens * price.input_per_m + billable_output * price.output_per_m
    ) / 1_000_000
    return round(cost, 6)
