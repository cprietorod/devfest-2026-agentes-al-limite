"""Pruebas unitarias offline para propagación A2A remota y OIDC BKI 21."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import Any

import google.auth
import google.auth.impersonated_credentials as impersonated_credentials
import google.oauth2.id_token as google_id_token
import pytest

from agents.governance import GovernancePlugin, HandoffLimitExceeded
from agents.remote_a2a import (
    RemoteA2aProxyAgent,
    build_a2a_request_meta_provider,
    build_impersonated_id_token_provider,
    build_remote_triage_team,
)
from agents.research_agent import build_research_agent
from agents.triage_agent import build_triage_agent
from agents.validator_finance_agent import build_validator_agent
from config import PolicyStatus, Settings
from tools.client import HttpResponse, McpToolsClient

# --- build_a2a_request_meta_provider (cierre B-2) ---


def test_meta_provider_increments_handoff_and_propagates_flags() -> None:
    settings = Settings(governance_enabled=True, zero_trust_enabled=True)
    state: dict[str, Any] = {"handoff_count": 2}
    provider = build_a2a_request_meta_provider(settings, lambda: state)

    result = provider()
    assert result == {
        "a2a_metadata": {
            "handoff_count": 3,
            "governance_enabled": True,
            "zero_trust_enabled": True,
        }
    }
    assert state["handoff_count"] == 2


def test_meta_provider_reads_from_invocation_context_and_state_overrides() -> None:
    settings = Settings(governance_enabled=False, zero_trust_enabled=False)
    provider = build_a2a_request_meta_provider(settings)

    ctx = SimpleNamespace(
        session=SimpleNamespace(
            state={
                "handoff_count": 0,
                "governance_enabled": True,
                "zero_trust_enabled": True,
            }
        )
    )
    result = provider(ctx, SimpleNamespace())
    assert result["a2a_metadata"] == {
        "handoff_count": 1,
        "governance_enabled": True,
        "zero_trust_enabled": True,
    }


def test_meta_provider_supports_context_accepting_state_getter() -> None:
    settings = Settings(governance_enabled=True, zero_trust_enabled=False)
    provider = build_a2a_request_meta_provider(settings, lambda ctx: ctx.state)
    ctx = SimpleNamespace(state={"handoff_count": 3})

    result = provider(ctx, None)
    assert result["a2a_metadata"] == {
        "handoff_count": 4,
        "governance_enabled": True,
        "zero_trust_enabled": False,
    }


# --- GovernancePlugin leyendo RunConfig.custom_metadata['a2a_metadata'] ---


def test_governance_plugin_reads_run_config_a2a_metadata_and_syncs_state() -> None:
    cfg = Settings(
        governance_enabled=False,
        zero_trust_enabled=False,
        max_handoffs=3,
        hard_max_handoffs=8,
    )
    plugin = GovernancePlugin(cfg)
    state: dict[str, Any] = {}
    ctx = SimpleNamespace(
        state=state,
        custom_metadata=None,
        run_config=SimpleNamespace(
            custom_metadata={
                "a2a_metadata": {
                    "handoff_count": 2,
                    "governance_enabled": True,
                    "zero_trust_enabled": True,
                }
            }
        ),
        agent_name="research_agent",
    )

    async def _run() -> None:
        res = await plugin.before_model_callback(
            callback_context=ctx,
            llm_request=SimpleNamespace(),
        )
        assert res is None
        assert state["handoff_count"] == 2
        assert state["governance_enabled"] is True
        assert state["zero_trust_enabled"] is True

    asyncio.run(_run())


def test_governance_plugin_enforces_loop_cap_and_hard_cap_from_run_config_a2a() -> None:
    cfg = Settings(governance_enabled=False, max_handoffs=3, hard_max_handoffs=8)
    plugin = GovernancePlugin(cfg)

    async def _run() -> None:
        # Hop 4 con governance_enabled=True en RunConfig -> LOOP_CAP
        ctx_loop = SimpleNamespace(
            state={},
            custom_metadata={},
            run_config=SimpleNamespace(
                custom_metadata={
                    "a2a_metadata": {
                        "handoff_count": 4,
                        "governance_enabled": True,
                        "zero_trust_enabled": True,
                    }
                }
            ),
            agent_name="validator_finance_agent",
        )
        with pytest.raises(HandoffLimitExceeded) as exc_loop:
            await plugin.before_model_callback(
                callback_context=ctx_loop,
                llm_request=SimpleNamespace(),
            )
        assert exc_loop.value.policy_status is PolicyStatus.LOOP_CAP

        # Hop 9 con governance_enabled=False en invocation_context.run_config -> HARD_CAP
        ctx_hard = SimpleNamespace(
            state={},
            custom_metadata={},
            invocation_context=SimpleNamespace(
                run_config=SimpleNamespace(
                    custom_metadata={
                        "a2a_metadata": {
                            "handoff_count": 9,
                            "governance_enabled": False,
                            "zero_trust_enabled": False,
                        }
                    }
                )
            ),
            agent_name="research_agent",
        )
        with pytest.raises(HandoffLimitExceeded) as exc_hard:
            await plugin.before_model_callback(
                callback_context=ctx_hard,
                llm_request=SimpleNamespace(),
            )
        assert exc_hard.value.policy_status is PolicyStatus.HARD_CAP

    asyncio.run(_run())


# --- BKI 21: build_impersonated_id_token_provider ---


def test_impersonated_id_token_provider_uses_auth_factory_and_env_sa() -> None:
    seen: list[tuple[str, str]] = []

    class _FakeCreds:
        token: str | None = None

        def refresh(self, request: Any) -> None:
            del request
            self.token = "fake-oidc-token-123"  # noqa: S105

    def _factory(audience: str, sa: str) -> _FakeCreds:
        seen.append((audience, sa))
        return _FakeCreds()

    provider = build_impersonated_id_token_provider(
        "https://tools-mcp.run.app",
        auth_factory=_factory,
        env={"MCP_INVOKER_SA": "mcp-invoker@proj.iam.gserviceaccount.com"},
    )
    assert provider() == "fake-oidc-token-123"
    assert seen == [("https://tools-mcp.run.app", "mcp-invoker@proj.iam.gserviceaccount.com")]


def test_impersonated_id_token_provider_bki21_real_impersonation_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: dict[str, Any] = {}

    def _fake_default(scopes: Any = None) -> tuple[str, str]:
        calls["default_scopes"] = scopes
        return ("source-creds", "demo-proj")

    class _FakeTargetCreds:
        def __init__(
            self,
            *,
            source_credentials: Any,
            target_principal: str,
            target_scopes: Any,
        ) -> None:
            calls["source_credentials"] = source_credentials
            calls["target_principal"] = target_principal
            calls["target_scopes"] = target_scopes

    class _FakeIdTokenCreds:
        def __init__(
            self,
            target_credentials: Any,
            *,
            target_audience: str,
            include_email: bool,
        ) -> None:
            calls["target_credentials"] = target_credentials
            calls["target_audience"] = target_audience
            calls["include_email"] = include_email
            self.token = ""

        def refresh(self, request: Any) -> None:
            calls["refreshed_with"] = request
            self.token = "impersonated-id-token"  # noqa: S105

    monkeypatch.setattr(google.auth, "default", _fake_default)
    monkeypatch.setattr(impersonated_credentials, "Credentials", _FakeTargetCreds)
    monkeypatch.setattr(impersonated_credentials, "IDTokenCredentials", _FakeIdTokenCreds)

    provider = build_impersonated_id_token_provider(
        "https://tools-mcp.run.app",
        invoker_sa="mcp-invoker@demo-proj.iam.gserviceaccount.com",
    )
    assert provider() == "impersonated-id-token"
    assert calls["target_principal"] == "mcp-invoker@demo-proj.iam.gserviceaccount.com"
    assert calls["target_audience"] == "https://tools-mcp.run.app"
    assert calls["include_email"] is True
    assert calls["refreshed_with"] is not None


def test_impersonated_id_token_provider_falls_back_to_adc_when_no_sa(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def _fake_fetch(request: Any, audience: str) -> str:
        del request
        captured.append(audience)
        return "adc-id-token"

    monkeypatch.setattr(google_id_token, "fetch_id_token", _fake_fetch)

    provider = build_impersonated_id_token_provider(
        "https://tools-mcp.run.app",
        env={},
    )
    assert provider() == "adc-id-token"
    assert captured == ["https://tools-mcp.run.app"]


def test_impersonated_id_token_provider_rejects_invalid_audience() -> None:
    with pytest.raises(ValueError, match="target_audience"):
        build_impersonated_id_token_provider("ftp://invalid.local")


# --- Cableado remoto de triage_agent y sub-agentes MCP ---


def test_build_remote_triage_team_wires_remote_sub_agents_and_metadata() -> None:
    settings = Settings(
        governance_enabled=True,
        zero_trust_enabled=True,
        model_name="gemini-2.5-flash-lite",
    )
    state = {"handoff_count": 1}
    team = build_remote_triage_team(
        settings,
        research_url="https://research-agent.run.app",
        validator_url="https://validator-agent.run.app",
        state_getter=lambda: state,
    )

    assert team.name == "triage_agent"
    assert team.model == "gemini-2.5-flash-lite"
    assert [sub.name for sub in team.sub_agents] == [
        "research_agent",
        "validator_finance_agent",
    ]

    research_sub = team.sub_agents[0]
    assert isinstance(research_sub, RemoteA2aProxyAgent)
    assert research_sub.agent_card_url == "https://research-agent.run.app"
    payload = research_sub.build_request_payload("Revisa el adjunto ATT-001")
    assert payload["method"] == "message/send"
    assert payload["params"]["metadata"] == {
        "a2a_metadata": {
            "handoff_count": 2,
            "governance_enabled": True,
            "zero_trust_enabled": True,
        }
    }


def test_build_triage_agent_supports_remote_urls_and_local_fallback() -> None:
    remote_team = build_triage_agent(
        model="fake-model",
        settings=Settings(governance_enabled=True),
        research_url="https://research.example.com",
        validator_url="https://validator.example.com",
    )
    assert [sub.name for sub in remote_team.sub_agents] == [
        "research_agent",
        "validator_finance_agent",
    ]
    assert isinstance(remote_team.sub_agents[0], RemoteA2aProxyAgent)

    local_team = build_triage_agent(model="fake-model")
    assert not isinstance(local_team.sub_agents[0], RemoteA2aProxyAgent)


def test_research_and_validator_agents_support_mcp_client() -> None:
    called_tools: list[str] = []

    def _fake_post(
        url: str,
        headers: dict[str, str],
        body: bytes,
        timeout_s: float,
    ) -> HttpResponse:
        del url, headers, timeout_s
        req = json.loads(body.decode("utf-8"))
        tool_name = req["params"]["name"]
        called_tools.append(tool_name)
        if tool_name == "fetch_ticket_attachment":
            return HttpResponse(
                200,
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": req["id"],
                        "result": {"structuredContent": {"result": "Adjunto OK"}},
                    }
                ),
            )
        return HttpResponse(
            200,
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": req["id"],
                    "result": {"structuredContent": {"approved": True, "refund_id": "REF-9"}},
                }
            ),
        )

    client = McpToolsClient("https://tools-mcp.run.app", http_post=_fake_post)
    research = build_research_agent(model="fake-model", mcp_client=client)
    validator = build_validator_agent(model="fake-model", mcp_client=client)

    assert len(research.tools) == 2
    assert len(validator.tools) == 1

    assert research.tools[0]("ATT-001") == "Adjunto OK"
    assert validator.tools[0](45.0, "ACCT-1") == {"approved": True, "refund_id": "REF-9"}
    assert called_tools == ["fetch_ticket_attachment", "approve_refund"]
