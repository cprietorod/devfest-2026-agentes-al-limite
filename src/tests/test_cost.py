"""Pruebas unitarias de telemetry/metrics.py (incluye tokens de pensamiento)."""

from __future__ import annotations

from types import SimpleNamespace

from config import MODEL_PRICES_USD_PER_M, ModelPrice
from telemetry.metrics import TokenUsage, estimate_cost_usd


def test_estimate_cost_counts_thinking_tokens_as_output() -> None:
    price = MODEL_PRICES_USD_PER_M["gemini-4-hydrogen"]
    usage = SimpleNamespace(
        prompt_token_count=100_000,
        candidates_token_count=10_000,
        thoughts_token_count=40_000,
    )
    # 0.1M * 1.65 + (0.01M + 0.04M) * 8.25 = 0.165 + 0.4125 = 0.5775
    assert estimate_cost_usd(usage, price) == 0.5775


def test_estimate_cost_handles_none_and_dict_metadata() -> None:
    price = ModelPrice(input_per_m=1.0, output_per_m=4.0)
    assert estimate_cost_usd(None, price) == 0.0

    usage_dict = {
        "prompt_token_count": 500_000,
        "candidates_token_count": 250_000,
        "thoughts_token_count": None,
    }
    # 0.5 * 1.0 + 0.25 * 4.0 = 1.5
    assert estimate_cost_usd(usage_dict, price) == 1.5


def test_token_usage_clamps_negative_values() -> None:
    parsed = TokenUsage.from_metadata(
        {"prompt_token_count": -10, "candidates_token_count": 5, "thoughts_token_count": -3}
    )
    assert parsed == TokenUsage(input_tokens=0, output_tokens=5, thoughts_tokens=0)
