"""Telemetría OpenTelemetry, métricas de costo y control de gasto local."""

from telemetry.events import (
    DashboardSpanProcessor,
    JsonlSpanProcessor,
    TelemetryEvent,
    sanitize_attrs,
)
from telemetry.metrics import TokenUsage, estimate_cost_usd
from telemetry.otel_config import setup_tracing
from telemetry.spend_ledger import (
    BudgetExceededError,
    SpendLedger,
    SpendLedgerCorruptedError,
)
from telemetry.stream_adapter import SessionAccumulator, StreamAdapter

__all__ = [
    "BudgetExceededError",
    "DashboardSpanProcessor",
    "JsonlSpanProcessor",
    "SessionAccumulator",
    "SpendLedger",
    "SpendLedgerCorruptedError",
    "StreamAdapter",
    "TelemetryEvent",
    "TokenUsage",
    "estimate_cost_usd",
    "sanitize_attrs",
    "setup_tracing",
]
