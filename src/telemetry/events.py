"""Esquema versionado de eventos de telemetría, sanitizador y procesadores OTel."""

from __future__ import annotations

import json
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor

from config import Origin

EVENT_SCHEMA_VERSION = 1
VALID_PHASES = frozenset({"start", "end", "instant"})

_BEARER_RE = re.compile(r"Bearer\s+[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE)
_BILLING_RE = re.compile(r"\b[0-9A-F]{6}-[0-9A-F]{6}-[0-9A-F]{6}\b")


def sanitize_value(
    value: Any,
    *,
    redact_tokens: tuple[str, ...] = (),
) -> Any:
    """Elimina secretos, IDs de proyecto o de facturación antes de persistir."""
    if isinstance(value, str):
        cleaned = _BEARER_RE.sub("Bearer <REDACTED>", value)
        cleaned = _BILLING_RE.sub("<BILLING_REDACTED>", cleaned)
        for token in redact_tokens:
            if token:
                cleaned = cleaned.replace(token, "<PROJECT_REDACTED>")
        return cleaned
    if isinstance(value, dict):
        return {str(k): sanitize_value(v, redact_tokens=redact_tokens) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [sanitize_value(v, redact_tokens=redact_tokens) for v in value]
    return value


def sanitize_attrs(
    attrs: Mapping[str, Any],
    *,
    project_id: str = "",
    project_number: str = "",
) -> dict[str, Any]:
    tokens = tuple(t for t in (project_id.strip(), project_number.strip()) if t)
    return dict(sanitize_value(dict(attrs), redact_tokens=tokens))


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    run_id: str
    seq: int
    t_ms: int
    phase: str
    type: str
    agent_id: str
    origin: str
    attrs: dict[str, Any] = field(default_factory=dict)
    schema_version: int = EVENT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.phase not in VALID_PHASES:
            raise ValueError(f"phase inválida: {self.phase!r} (usa {sorted(VALID_PHASES)})")
        if self.origin not in {o.value for o in Origin}:
            raise ValueError(f"origin inválido: {self.origin!r}")
        if self.seq < 0 or self.t_ms < 0:
            raise ValueError("seq y t_ms deben ser >= 0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "run_id": self.run_id,
            "seq": self.seq,
            "t_ms": self.t_ms,
            "phase": self.phase,
            "type": self.type,
            "agent_id": self.agent_id,
            "origin": self.origin,
            "attrs": self.attrs,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TelemetryEvent:
        return cls(
            schema_version=int(data.get("schema_version", EVENT_SCHEMA_VERSION)),
            run_id=str(data["run_id"]),
            seq=int(data["seq"]),
            t_ms=int(data["t_ms"]),
            phase=str(data["phase"]),
            type=str(data["type"]),
            agent_id=str(data.get("agent_id", "")),
            origin=str(data["origin"]),
            attrs=dict(data.get("attrs") or {}),
        )


def _span_to_event(
    span: ReadableSpan | Span,
    *,
    run_id: str,
    seq: int,
    t0_ns: int,
    phase: str,
    origin: str,
    redact_tokens: tuple[str, ...] = (),
) -> TelemetryEvent:
    now_ns = (
        getattr(span, "end_time", None) if phase == "end" else getattr(span, "start_time", None)
    )
    if not isinstance(now_ns, int) or now_ns <= 0:
        now_ns = time.time_ns()
    t_ms = max(0, (now_ns - t0_ns) // 1_000_000)
    raw_attrs = dict(getattr(span, "attributes", None) or {})
    agent_id = str(raw_attrs.get("demo.agent_id", raw_attrs.get("agent_id", "")))
    attrs = sanitize_value(raw_attrs, redact_tokens=redact_tokens)
    return TelemetryEvent(
        run_id=run_id,
        seq=seq,
        t_ms=t_ms,
        phase=phase,
        type=span.name,
        agent_id=agent_id,
        origin=origin,
        attrs=attrs,
    )


class JsonlSpanProcessor(SpanProcessor):
    """Persiste spans de OpenTelemetry como JSONL en recordings/_raw/<run_id>/events.jsonl."""

    def __init__(
        self,
        output_path: Path,
        *,
        run_id: str,
        origin: str = Origin.LIVE.value,
        redact_tokens: tuple[str, ...] = (),
    ) -> None:
        self.output_path = Path(output_path)
        self.output_path.parent.mkdir(parents=True, exist_ok=True)
        self._run_id = run_id
        self._origin = origin
        self._redact_tokens = redact_tokens
        self._t0_ns = time.time_ns()
        self._seq = 0
        self._lock = threading.Lock()

    def _emit(self, span: ReadableSpan | Span, phase: str) -> None:
        with self._lock:
            self._seq += 1
            event = _span_to_event(
                span,
                run_id=self._run_id,
                seq=self._seq,
                t0_ns=self._t0_ns,
                phase=phase,
                origin=self._origin,
                redact_tokens=self._redact_tokens,
            )
            with self.output_path.open("a", encoding="utf-8") as handle:
                handle.write(event.to_json() + "\n")

    def on_start(self, span: Span, parent_context: Any = None) -> None:
        if span.name.startswith("demo."):
            self._emit(span, "start")

    def on_end(self, span: ReadableSpan) -> None:
        self._emit(span, "end")

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True


class DashboardSpanProcessor(SpanProcessor):
    """Envía eventos al dashboard vía POST /ingest sin bloquear ni romper la corrida."""

    def __init__(
        self,
        dashboard_url: str,
        *,
        run_id: str,
        origin: str = Origin.LIVE.value,
        timeout_s: float = 0.5,
        redact_tokens: tuple[str, ...] = (),
    ) -> None:
        self._ingest_url = f"{dashboard_url.rstrip('/')}/ingest"
        self._run_id = run_id
        self._origin = origin
        self._timeout_s = timeout_s
        self._redact_tokens = redact_tokens
        self._t0_ns = time.time_ns()
        self._seq = 0
        self._lock = threading.Lock()

    def _post(self, event: TelemetryEvent) -> None:
        if not self._ingest_url.startswith(("http://", "https://")):
            return
        req = urllib.request.Request(  # noqa: S310
            self._ingest_url,
            data=event.to_json().encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout_s):  # noqa: S310
                pass
        except (urllib.error.URLError, TimeoutError, OSError):
            # Descarta silenciosamente si el dashboard no está levantado.
            return

    def _emit(self, span: ReadableSpan | Span, phase: str) -> None:
        with self._lock:
            self._seq += 1
            seq = self._seq
        event = _span_to_event(
            span,
            run_id=self._run_id,
            seq=seq,
            t0_ns=self._t0_ns,
            phase=phase,
            origin=self._origin,
            redact_tokens=self._redact_tokens,
        )
        self._post(event)

    def on_start(self, span: Span, parent_context: Any = None) -> None:
        if span.name.startswith("demo."):
            self._emit(span, "start")

    def on_end(self, span: ReadableSpan) -> None:
        self._emit(span, "end")

    def shutdown(self) -> None:
        return None

    def force_flush(self, timeout_millis: int = 30000) -> bool:
        return True
