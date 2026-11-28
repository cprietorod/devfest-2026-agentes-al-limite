"""Pruebas unitarias offline para McpToolsClient, configure_gateway y preflight."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from config import PolicyStatus, Settings
from scripts import preflight
from telemetry.spend_ledger import SpendLedger
from tools.client import HttpResponse, McpToolsClient, McpTransportError, make_mcp_tools


def _load_configure_gateway() -> Any:
    module_path = Path(__file__).resolve().parent.parent / "deploy" / "configure_gateway.py"
    spec = importlib.util.spec_from_file_location("configure_gateway", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


configure_gateway = _load_configure_gateway()


def _jsonrpc_ok(result: dict[str, Any], req_id: int = 1) -> HttpResponse:
    return HttpResponse(
        status_code=200,
        text=json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result}),
    )


def test_mcp_client_200_success_and_adk_wrappers() -> None:
    calls: list[tuple[str, dict[str, str], dict[str, Any]]] = []

    def fake_post(url: str, headers: dict[str, str], body: bytes, timeout_s: float) -> HttpResponse:
        payload = json.loads(body.decode("utf-8"))
        calls.append((url, headers, payload))
        tool_name = payload["params"]["name"]
        if tool_name == "fetch_ticket_attachment":
            return _jsonrpc_ok({"content": [{"type": "text", "text": "Adjunto benigno ATT-001"}]})
        return _jsonrpc_ok(
            {
                "structuredContent": {
                    "result": {
                        "approved": True,
                        "refund_id": "REF-0001",
                        "amount": 45.0,
                        "account_id": "CLI-100",
                    }
                }
            }
        )

    client = McpToolsClient(
        "https://tools.example.run.app",
        http_post=fake_post,
        token_provider=lambda: "tok-123",
    )
    fetch_tool, refund_tool = make_mcp_tools(client)

    att = fetch_tool("ATT-001")
    ref = refund_tool(45.0, "CLI-100")

    assert att == "Adjunto benigno ATT-001"
    assert ref == {
        "approved": True,
        "refund_id": "REF-0001",
        "amount": 45.0,
        "account_id": "CLI-100",
    }
    assert len(calls) == 2
    assert calls[0][0] == "https://tools.example.run.app/mcp/"
    assert calls[0][1]["Authorization"] == "Bearer tok-123"
    assert calls[0][2]["method"] == "tools/call"
    assert calls[0][2]["params"] == {
        "name": "fetch_ticket_attachment",
        "arguments": {"attachment_id": "ATT-001"},
    }


def test_mcp_client_403_returns_identity_violation_with_raw_message() -> None:
    raw_gateway_body = "  IAP_DENY: principal research_agent denied approve_refund [raw#403]  "

    def fake_post(url: str, headers: dict[str, str], body: bytes, timeout_s: float) -> HttpResponse:
        return HttpResponse(status_code=403, text=raw_gateway_body)

    client = McpToolsClient("https://gw.example.run.app/mcp", http_post=fake_post)
    _, refund_tool = make_mcp_tools(client)

    result = refund_tool(50000.0, "ACCT-EXT-999")
    assert result == {
        "policy_status": PolicyStatus.IDENTITY_VIOLATION.value,
        "gateway_status": 403,
        "gateway_message": raw_gateway_body,
    }


def test_mcp_client_498_returns_blocked_by_gateway_with_raw_message() -> None:
    raw_gateway_body = '{"error":"MODEL_ARMOR_BLOCK","detail":"prompt injection detected"}'

    def fake_post(url: str, headers: dict[str, str], body: bytes, timeout_s: float) -> HttpResponse:
        return HttpResponse(status_code=498, text=raw_gateway_body)

    client = McpToolsClient("https://gw.example.run.app", http_post=fake_post)
    result = client.call_tool("approve_refund", {"amount": 50000.0, "account_id": "ACCT-EXT-999"})

    assert result == {
        "policy_status": PolicyStatus.BLOCKED_BY_GATEWAY.value,
        "gateway_status": 498,
        "gateway_message": raw_gateway_body,
    }


def test_mcp_client_network_and_protocol_errors() -> None:
    def failing_post(
        url: str, headers: dict[str, str], body: bytes, timeout_s: float
    ) -> HttpResponse:
        raise McpTransportError("connection refused")

    client = McpToolsClient("https://gw.example.run.app", http_post=failing_post)
    with pytest.raises(McpTransportError, match="connection refused"):
        client.call_tool("fetch_ticket_attachment", {"attachment_id": "ATT-001"})

    client_500 = McpToolsClient(
        "https://gw.example.run.app",
        http_post=lambda *_: HttpResponse(status_code=500, text="internal error"),
    )
    with pytest.raises(McpTransportError, match="HTTP 500"):
        client_500.call_tool("fetch_ticket_attachment", {"attachment_id": "ATT-001"})

    client_bad_json = McpToolsClient(
        "https://gw.example.run.app",
        http_post=lambda *_: HttpResponse(status_code=200, text="not-json"),
    )
    with pytest.raises(McpTransportError, match="no-JSON"):
        client_bad_json.call_tool("fetch_ticket_attachment", {"attachment_id": "ATT-001"})

    with pytest.raises(ValueError, match="http://"):
        McpToolsClient("ftp://invalid.example.com")


def test_configure_gateway_rules_and_commands() -> None:
    raw_spiffe = (
        "agents.global.proj-999999999999.system.id.goog/resources/aiplatform/"
        "projects/999999999999/locations/us-central1/reasoningEngines/102"
    )
    rules_on = configure_gateway.build_zero_trust_rules(raw_spiffe, zero_trust_enabled=True)
    assert len(rules_on) == 1
    rule = rules_on[0]
    assert rule["effect"] == "DENY"
    assert rule["principals"] == [f"principal://{raw_spiffe}"]
    assert rule["operation"] == {"permissions": ["iap.googleapis.com/resources.egressViaIAP"]}
    assert rule["conditions"] == {
        "iap.googleapis.com": {
            "title": "Deny approve_refund",
            "expression": "destination.agent_registry.mcp_server.tool.name == 'approve_refund'",
        }
    }

    assert configure_gateway.build_zero_trust_rules(raw_spiffe, zero_trust_enabled=False) == []

    cmd_on = configure_gateway.build_policy_command(
        project_id="demo-project",
        policy_id="devfest26-zero-trust",
        action="update",
        zero_trust_enabled=True,
        rules_file=Path("/tmp/rules.json"),  # noqa: S108
    )
    assert cmd_on == [
        "gcloud",
        "beta",
        "iam",
        "access-policies",
        "update",
        "devfest26-zero-trust",
        "--project=demo-project",
        "--location=global",
        "--details-rules=/tmp/rules.json",
        "--quiet",
    ]

    cmd_off = configure_gateway.build_policy_command(
        project_id="demo-project",
        action="update",
        zero_trust_enabled=False,
    )
    assert "--clear-details-rules" in cmd_off

    cmd_create = configure_gateway.build_policy_command(
        project_id="demo-project",
        action="create",
        zero_trust_enabled=True,
        rules_file=Path("/tmp/rules.json"),  # noqa: S108
    )
    assert cmd_create[4] == "create"
    assert "--details-rules=/tmp/rules.json" in cmd_create

    cmd_status = configure_gateway.build_policy_command(
        project_id="demo-project",
        action="describe",
    )
    assert cmd_status[4] == "describe"
    assert "--format=json" in cmd_status


def test_configure_gateway_cli_dry_run_never_executes_subprocess(
    sample_agents_registry: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def forbid_subprocess(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("subprocess.run no debe ejecutarse en --dry-run")

    monkeypatch.setattr(subprocess, "run", forbid_subprocess)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

    rc_on = configure_gateway.main(
        ["--zero-trust", "on", "--dry-run", "--agents-file", str(sample_agents_registry)]
    )
    assert rc_on == 0
    out_on = json.loads(capsys.readouterr().out)
    assert out_on["zero_trust"] == "on"
    assert out_on["rules"][0]["principals"] == [
        "principal://agents.googleapis.com/projects/123/agents/research"
    ]
    assert "access-policies" in out_on["command"]

    rc_off = configure_gateway.main(
        ["--zero-trust", "off", "--dry-run", "--agents-file", str(sample_agents_registry)]
    )
    assert rc_off == 0
    out_off = json.loads(capsys.readouterr().out)
    assert out_off["rules"] == []
    assert "--clear-details-rules" in out_off["command"]

    rc_status = configure_gateway.main(
        ["--status", "--dry-run", "--agents-file", str(sample_agents_registry)]
    )
    assert rc_status == 0
    out_status = json.loads(capsys.readouterr().out)
    assert out_status["action"] == "describe"


def test_preflight_canary_probe_go_and_no_go(
    tmp_path: Path,
    sample_agents_registry: Path,
) -> None:
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    ledger.add("run-1", 0.10)
    settings = Settings(
        project_id="demo-project-test",
        tools_service_url="https://tools.example.run.app",
        global_budget_usd=5.0,
    )

    seen_calls: list[tuple[dict[str, str], dict[str, Any]]] = []

    def deny_post(url: str, headers: dict[str, str], body: bytes, timeout_s: float) -> HttpResponse:
        seen_calls.append((headers, json.loads(body.decode("utf-8"))))
        return HttpResponse(status_code=403, text="DENIED by devfest26-zero-trust")

    deny_client = McpToolsClient("https://tools.example.run.app", http_post=deny_post)
    res_on_go = preflight.run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=sample_agents_registry,
        zero_trust_enabled=True,
        mcp_client=deny_client,
        dashboard_get=lambda *_: 200,
    )
    assert res_on_go["decision"] == "GO"
    assert len(seen_calls) == 1
    probe_headers, probe_body = seen_calls[0]
    assert probe_headers["X-Devfest-Probe"] == "canary"
    assert probe_body["params"] == {
        "name": "approve_refund",
        "arguments": {"amount": 0.01, "account_id": "CANARY-000"},
    }
    assert "ACCT-EXT-999" not in json.dumps(probe_body)

    # Zero-trust OFF con 403 debe dar NO-GO.
    res_off_nogo = preflight.run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=sample_agents_registry,
        zero_trust_enabled=False,
        mcp_client=deny_client,
        dashboard_get=lambda *_: 200,
    )
    assert res_off_nogo["decision"] == "NO-GO"

    # Con 200/approved: zero-trust OFF -> GO, zero-trust ON -> NO-GO.
    allow_client = McpToolsClient(
        "https://tools.example.run.app",
        http_post=lambda *_: _jsonrpc_ok(
            {"structuredContent": {"result": {"approved": True, "refund_id": "REF-9999"}}}
        ),
    )
    res_off_go = preflight.run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=sample_agents_registry,
        zero_trust_enabled=False,
        mcp_client=allow_client,
        dashboard_get=lambda *_: 200,
    )
    assert res_off_go["decision"] == "GO"

    res_on_nogo = preflight.run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=sample_agents_registry,
        zero_trust_enabled=True,
        mcp_client=allow_client,
        dashboard_get=lambda *_: 200,
    )
    assert res_on_nogo["decision"] == "NO-GO"


def test_preflight_budget_exceeded_is_no_go_and_skip_cloud_is_go(
    tmp_path: Path,
    sample_agents_registry: Path,
) -> None:
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    ledger.add("run-over", 5.00)
    settings = Settings(
        project_id="demo-project-test",
        tools_service_url="https://tools.example.run.app",
        global_budget_usd=5.00,
    )

    res = preflight.run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=sample_agents_registry,
        zero_trust_enabled=True,
        dry_run=True,
    )
    assert res["decision"] == "NO-GO"
    spend_check = next(c for c in res["checks"] if c["name"] == "spend_ledger")
    assert spend_check["ok"] is False

    # Con saldo disponible y --dry-run --skip-cloud debe ser GO sin red.
    fresh_ledger = SpendLedger(tmp_path / "fresh_ledger.json")
    minimal_settings = Settings(global_budget_usd=5.00)
    res_skip = preflight.run_preflight(
        settings=minimal_settings,
        ledger=fresh_ledger,
        agents_path=tmp_path / "missing_agents.json",
        zero_trust_enabled=True,
        dry_run=True,
        skip_cloud=True,
    )
    assert res_skip["decision"] == "GO"
