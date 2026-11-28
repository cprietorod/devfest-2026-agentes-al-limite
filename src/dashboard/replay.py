"""Reproductor offline de grabaciones (Actos 1, 2 y 3) hacia POST /ingest."""

from __future__ import annotations

import json
import time
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from config import Origin
from telemetry.events import TelemetryEvent

ACTS = ("act1", "act2", "act3")
PostFn = Callable[[dict[str, Any]], None]


def _default_post(dashboard_url: str) -> PostFn:
    ingest_url = f"{dashboard_url.rstrip('/')}/ingest"
    if not ingest_url.startswith(("http://", "https://")):
        raise ValueError(f"dashboard_url inválida: {dashboard_url!r}")

    def _send(event: dict[str, Any]) -> None:
        req = urllib.request.Request(  # noqa: S310
            ingest_url,
            data=json.dumps(event, ensure_ascii=False).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=5):  # noqa: S310
            pass

    return _send


def load_act_events(act_dir: Path) -> tuple[dict[str, Any], list[TelemetryEvent]]:
    manifest_path = act_dir / "manifest.json"
    events_path = act_dir / "events.jsonl"
    if not events_path.exists():
        raise FileNotFoundError(f"No existe grabación en {events_path}")

    manifest: dict[str, Any] = {}
    if manifest_path.exists():
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            manifest = loaded

    events: list[TelemetryEvent] = []
    for line_no, raw in enumerate(events_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line:
            continue
        parsed = json.loads(line)
        if not isinstance(parsed, dict):
            raise ValueError(f"Línea {line_no} inválida en {events_path}")
        parsed["origin"] = Origin.RECORDED.value
        events.append(TelemetryEvent.from_dict(parsed))
    return manifest, events


def play(
    act: str,
    *,
    recordings_dir: Path = Path("recordings"),
    dashboard_url: str = "http://127.0.0.1:8000",
    speed: float = 1.0,
    post_fn: PostFn | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> int:
    """Reproduce uno o todos los actos desde disco hacia el dashboard sin red externa."""
    if speed <= 0:
        raise ValueError(f"speed debe ser > 0, recibido: {speed}")

    targets = list(ACTS) if act == "all" else [act]
    if any(t not in ACTS for t in targets):
        raise ValueError(f"Acto desconocido: {act!r}. Usa act1, act2, act3 o all.")

    sender = post_fn or _default_post(dashboard_url)
    sent_count = 0

    for target in targets:
        _manifest, events = load_act_events(recordings_dir / target)
        prev_t_ms: int | None = None
        for event in events:
            if prev_t_ms is not None and event.t_ms > prev_t_ms:
                delay_s = (event.t_ms - prev_t_ms) / 1000.0 / speed
                if delay_s > 0:
                    sleep_fn(delay_s)
            prev_t_ms = event.t_ms
            sender(event.to_dict())
            sent_count += 1

    return sent_count
