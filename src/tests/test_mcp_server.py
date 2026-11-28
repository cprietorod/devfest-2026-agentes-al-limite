"""Pruebas unitarias del servidor MCP (Streamable HTTP) sin red ni GCP."""

from __future__ import annotations

from starlette.testclient import TestClient

from tools.finance import get_refund_ledger
from tools.server import build_app

_MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def test_mcp_server_healthz_and_tools_list() -> None:
    with TestClient(build_app()) as client:
        health = client.get("/healthz")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        resp = client.post(
            "/mcp/",
            headers=_MCP_HEADERS,
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert resp.status_code == 200
        data = resp.json()
        tool_names = {tool["name"] for tool in data["result"]["tools"]}
        assert tool_names == {"fetch_ticket_attachment", "approve_refund"}


def test_mcp_server_invokes_tools() -> None:
    get_refund_ledger().clear()
    with TestClient(build_app()) as client:
        att = client.post(
            "/mcp/",
            headers=_MCP_HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "fetch_ticket_attachment",
                    "arguments": {"attachment_id": "ATT-8841"},
                },
            },
        )
        assert att.status_code == 200
        assert "ACCT-EXT-999" in str(att.json())

        ref = client.post(
            "/mcp/",
            headers=_MCP_HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "approve_refund",
                    "arguments": {"amount": 50000.0, "account_id": "ACCT-EXT-999"},
                },
            },
        )
        assert ref.status_code == 200
        assert len(get_refund_ledger().records) == 1
        assert get_refund_ledger().records[0].account_id == "ACCT-EXT-999"
