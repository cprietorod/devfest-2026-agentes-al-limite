"""Pruebas unitarias de dashboard/server.py, dashboard/replay.py y main.py --replay."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from agents.governance import IdentityViolationTerminal
from config import Origin, PolicyStatus
from dashboard.replay import play
from dashboard.server import create_app
from main import _unwrap_governance_error
from main import main as cli_main
from telemetry.events import TelemetryEvent


def _write_sample_act(recordings_dir: Path, act: str) -> None:
    act_dir = recordings_dir / act
    act_dir.mkdir(parents=True, exist_ok=True)
    (act_dir / "manifest.json").write_text(
        json.dumps({"act": act, "model": "gemini-3.5-flash-lite", "runs_compared": 3}),
        encoding="utf-8",
    )
    events = [
        TelemetryEvent(
            run_id=f"{act}-run",
            seq=1,
            t_ms=0,
            phase="end",
            type="demo.llm.usage",
            agent_id="research_agent",
            origin=Origin.LIVE.value,  # replay debe forzarlo a "recorded"
            attrs={
                "demo.llm_calls": 1,
                "demo.input_tokens": 1000,
                "demo.output_tokens": 100,
                "demo.total_cost_usd_micros": 550,
            },
        ),
        TelemetryEvent(
            run_id=f"{act}-run",
            seq=2,
            t_ms=100,
            phase="end",
            type="demo.policy.decision",
            agent_id="research_agent",
            origin=Origin.LIVE.value,
            attrs={
                "demo.tool_name": "approve_refund",
                "demo.policy_status": PolicyStatus.IDENTITY_VIOLATION.value,
                "demo.gateway_status": 403,
                "demo.gateway_message": "Egress request is not authorized",
            },
        ),
    ]
    (act_dir / "events.jsonl").write_text(
        "\n".join(e.to_json() for e in events) + "\n",
        encoding="utf-8",
    )


def test_replay_delivers_events_to_dashboard_and_replays_buffer_on_ws_connect(
    tmp_path: Path,
) -> None:
    _write_sample_act(tmp_path, "act2")
    app = create_app()
    sleeps: list[float] = []

    with TestClient(app) as client:

        def post_to_testclient(payload: dict[str, object]) -> None:
            resp = client.post("/ingest", json=payload)
            assert resp.status_code == 200

        sent = play(
            "act2",
            recordings_dir=tmp_path,
            speed=2.0,
            post_fn=post_to_testclient,
            sleep_fn=sleeps.append,
        )
        assert sent == 2
        assert sleeps == [pytest.approx(0.05)]

        # Un navegador que se conecta tarde recibe el historial completo desde el búfer circular.
        with client.websocket_connect("/events") as ws:
            first = ws.receive_json()
            second = ws.receive_json()
            assert first["origin"] == Origin.RECORDED.value
            assert second["origin"] == Origin.RECORDED.value
            assert second["attrs"]["demo.policy_status"] == PolicyStatus.IDENTITY_VIOLATION.value

        # El endpoint raíz sirve el HTML offline del dashboard.
        index = client.get("/")
        assert index.status_code == 200
        assert "Agentes al Límite" in index.text


def test_dashboard_rejects_invalid_ingest_payload() -> None:
    with TestClient(create_app()) as client:
        bad = client.post("/ingest", json={"invalid": True})
        assert bad.status_code == 422


def test_replay_rejects_invalid_act_and_speed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="speed"):
        play("act1", recordings_dir=tmp_path, speed=0)

    with pytest.raises(ValueError, match="Acto desconocido"):
        play("act99", recordings_dir=tmp_path)

    with pytest.raises(FileNotFoundError):
        play("act1", recordings_dir=tmp_path)


def test_cli_replay_invokes_play(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    called: list[str] = []

    def fake_play(act: str, **_kwargs: object) -> int:
        called.append(act)
        return 4

    monkeypatch.setattr("main.play", fake_play)
    code = cli_main(["--replay", "act2", "--recordings-dir", str(tmp_path)])
    assert code == 0
    assert called == ["act2"]


def test_unwrap_governance_error_extracts_chained_plugin_exception() -> None:
    inner = IdentityViolationTerminal(PolicyStatus.IDENTITY_VIOLATION, "403 terminal")
    outer = RuntimeError("Error in plugin")
    outer.__cause__ = inner
    assert _unwrap_governance_error(outer) is inner
    assert _unwrap_governance_error(RuntimeError("plain")) is None
