"""Configuración única de OpenTelemetry antes de importar ADK."""

from __future__ import annotations

from pathlib import Path

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider

from config import Origin
from telemetry.events import DashboardSpanProcessor, JsonlSpanProcessor


def setup_tracing(
    run_id: str,
    *,
    origin: str = Origin.LIVE.value,
    dashboard_url: str | None = None,
    jsonl_path: Path | None = None,
    gcp: bool = False,
    redact_tokens: tuple[str, ...] = (),
) -> TracerProvider:
    """Crea y registra un TracerProvider con procesadores JSONL y Dashboard."""
    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": "devfest-bogota-2026-agentops-demo",
                "demo.run_id": run_id,
                "demo.origin": origin,
            }
        )
    )

    if jsonl_path is not None:
        provider.add_span_processor(
            JsonlSpanProcessor(
                jsonl_path,
                run_id=run_id,
                origin=origin,
                redact_tokens=redact_tokens,
            )
        )

    if dashboard_url:
        provider.add_span_processor(
            DashboardSpanProcessor(
                dashboard_url,
                run_id=run_id,
                origin=origin,
                redact_tokens=redact_tokens,
            )
        )

    if gcp:
        # shortcut: exportador OTLP hacia telemetry.googleapis.com se conecta en T-0c.
        pass

    trace.set_tracer_provider(provider)
    return provider
