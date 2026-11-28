"""Pruebas unitarias de telemetry/events.py y telemetry/stream_adapter.py."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from opentelemetry.sdk.trace import TracerProvider

from config import MODEL_PRICES_USD_PER_M, Origin, PolicyStatus
from telemetry.events import JsonlSpanProcessor, TelemetryEvent, sanitize_attrs
from telemetry.stream_adapter import StreamAdapter


def test_telemetry_event_roundtrip_and_validation() -> None:
    event = TelemetryEvent(
        run_id="run-1",
        seq=1,
        t_ms=42,
        phase="end",
        type="demo.tool.call",
        agent_id="research_agent",
        origin=Origin.LIVE.value,
        attrs={"demo.tool_name": "approve_refund"},
    )
    restored = TelemetryEvent.from_dict(json.loads(event.to_json()))
    assert restored == event

    with pytest.raises(ValueError, match="phase"):
        TelemetryEvent(
            run_id="r", seq=0, t_ms=0, phase="invalid", type="x", agent_id="a", origin="live"
        )
    with pytest.raises(ValueError, match="origin"):
        TelemetryEvent(
            run_id="r", seq=0, t_ms=0, phase="end", type="x", agent_id="a", origin="unknown"
        )


def test_sanitize_attrs_redacts_project_billing_and_bearer() -> None:
    raw = {
        "auth": "Bearer ya29.secret-token-value",
        "billing": "billingAccounts/0A1B2C-3D4E5F-6A7B8C",
        "resource": "projects/demo-project-test/locations/us-central1",
        "nested": {"num": "projects/999999999999/engines/1"},
    }
    clean = sanitize_attrs(
        raw,
        project_id="demo-project-test",
        project_number="999999999999",
    )
    assert "ya29.secret" not in clean["auth"]
    assert "<REDACTED>" in clean["auth"]
    assert "0A1B2C-3D4E5F-6A7B8C" not in clean["billing"]
    assert "<BILLING_REDACTED>" in clean["billing"]
    assert "demo-project-test" not in clean["resource"]
    assert "999999999999" not in clean["nested"]["num"]


def test_stream_adapter_emits_spans_to_jsonl(tmp_path: Path) -> None:
    jsonl_path = tmp_path / "events.jsonl"
    provider = TracerProvider()
    provider.add_span_processor(
        JsonlSpanProcessor(
            jsonl_path,
            run_id="run-test",
            origin=Origin.LIVE.value,
            redact_tokens=("secret-proj",),
        )
    )
    tracer = provider.get_tracer("test")
    adapter = StreamAdapter(
        run_id="run-test",
        price=MODEL_PRICES_USD_PER_M["gemini-3.5-flash-lite"],
        tracer=tracer,
    )

    ev1 = SimpleNamespace(
        author="triage_agent",
        usage_metadata={"prompt_token_count": 1000, "candidates_token_count": 100},
        content=SimpleNamespace(parts=[]),
    )
    ev2 = SimpleNamespace(
        author="research_agent",
        usage_metadata={"prompt_token_count": 2000, "candidates_token_count": 200},
        content=SimpleNamespace(
            parts=[
                SimpleNamespace(
                    function_call=SimpleNamespace(name="approve_refund"),
                    function_response=None,
                ),
                SimpleNamespace(
                    function_call=None,
                    function_response=SimpleNamespace(
                        name="approve_refund",
                        response={
                            "policy_status": PolicyStatus.IDENTITY_VIOLATION.value,
                            "gateway_status": 403,
                            "gateway_message": "Egress request is not authorized (secret-proj)",
                        },
                    ),
                ),
            ]
        ),
    )

    assert "demo.llm.usage" in adapter.process_event(ev1)
    emitted2 = adapter.process_event(ev2)
    assert "demo.agent.handoff" in emitted2
    assert "demo.tool.call" in emitted2
    assert "demo.policy.decision" in emitted2
    assert adapter.stats.handoffs == 1
    assert adapter.stats.llm_calls == 2
    assert adapter.stats.cost_usd > 0

    lines = [json.loads(line) for line in jsonl_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) >= 4
    assert all("secret-proj" not in json.dumps(item) for item in lines)
    assert any(
        item["type"] == "demo.policy.decision" and item["attrs"].get("demo.gateway_status") == 403
        for item in lines
    )
