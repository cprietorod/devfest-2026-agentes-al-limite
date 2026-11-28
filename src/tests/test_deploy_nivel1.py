"""Pruebas unitarias offline para despliegue Nivel 1 (3 agentes, Gateway y Agent Registry)."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from vertexai import types


def _load_deploy_module(module_name: str, filename: str) -> Any:
    module_path = Path(__file__).resolve().parent.parent / "deploy" / filename
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


deploy_agents = _load_deploy_module("deploy_agents", "deploy_agents.py")
configure_gateway = _load_deploy_module("configure_gateway_nivel1", "configure_gateway.py")


def test_deploy_agents_full_dry_run_order_identity_gateway_and_env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    agents_file = tmp_path / "agents.json"
    agents_file.write_text(
        json.dumps(
            {
                "project_id": "demo-project-test",
                "location": "us-central1",
                "tools_service_url": "https://tools-mcp.example.run.app",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    def forbid_gcp(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("No debe invocar GCP en --dry-run")

    monkeypatch.setattr(deploy_agents, "load_dotenv", lambda *a, **kw: False)
    monkeypatch.setattr(deploy_agents, "ensure_staging_bucket", forbid_gcp)
    monkeypatch.setattr(deploy_agents.vertexai, "Client", forbid_gcp)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "demo-project-test")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    monkeypatch.setenv("MCP_INVOKER_SA", "mcp-invoker@demo-project-test.iam.gserviceaccount.com")

    gateway_resource = (
        "projects/demo-project-test/locations/us-central1/agentGateways/devfest26-egress-gw"
    )
    rc = deploy_agents.main(
        [
            "--mode",
            "full",
            "--gateway-resource",
            gateway_resource,
            "--agents-file",
            str(agents_file),
            "--dry-run",
        ]
    )
    assert rc == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["mode"] == "full"
    assert payload["gateway_resource"] == gateway_resource
    assert payload["deploy_order"] == [
        "validator_finance_agent",
        "research_agent",
        "triage_agent",
    ]

    agent_entries = payload["agents"]
    assert [entry["agent_key"] for entry in agent_entries] == [
        "validator_finance_agent",
        "research_agent",
        "triage_agent",
    ]

    for entry in agent_entries:
        cfg = entry["config"]
        assert cfg["identity_type"] == "AGENT_IDENTITY"
        assert cfg["agent_gateway_config"] == {
            "agent_to_anywhere_config": {
                "agent_gateway": gateway_resource,
            }
        }
        env_vars = cfg["env_vars"]
        assert env_vars["ADK_MAX_LLM_CALLS"] == "12"
        assert env_vars["GOOGLE_CLOUD_LOCATION"] == "global"
        assert env_vars["TOOLS_SERVICE_URL"] == "https://tools-mcp.example.run.app"
        assert env_vars["MCP_INVOKER_SA"] == "mcp-invoker@demo-project-test.iam.gserviceaccount.com"
        assert env_vars["GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY"] == "true"

        # Valida contra el esquema real de google-cloud-aiplatform==2.10.0
        validated = types.AgentEngineConfig(
            display_name=cfg["display_name"],
            staging_bucket=cfg["staging_bucket"],
            identity_type=types.IdentityType.AGENT_IDENTITY,
            agent_gateway_config=cfg["agent_gateway_config"],
        )
        assert validated.agent_gateway_config is not None
        assert validated.agent_gateway_config.agent_to_anywhere_config is not None
        assert (
            validated.agent_gateway_config.agent_to_anywhere_config.agent_gateway
            == gateway_resource
        )


def test_deploy_agents_t0a_mode_preserved_and_invalid_gateway_rejected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "demo-project-test")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")

    rc_t0a = deploy_agents.main(["--mode", "t0a", "--dry-run"])
    assert rc_t0a == 0
    out_t0a = json.loads(capsys.readouterr().out)
    assert out_t0a["display_name"] == "devfest26-t0a-probe"
    assert out_t0a["identity_type"] == "AGENT_IDENTITY"

    rc_bad = deploy_agents.main(
        [
            "--mode",
            "full",
            "--gateway-resource",
            "invalid/gateway/name",
            "--agents-file",
            str(tmp_path / "agents.json"),
            "--dry-run",
        ]
    )
    assert rc_bad == 2


def test_save_agent_record_persists_all_three_agents_and_gateway(tmp_path: Path) -> None:
    agents_file = tmp_path / "agents.json"
    agents_file.write_text(
        json.dumps({"tools_service_url": "https://tools.example.run.app"}),
        encoding="utf-8",
    )
    gateway = "projects/demo-project-test/locations/us-central1/agentGateways/devfest26-egress-gw"

    for idx, agent_key in enumerate(deploy_agents.FULL_DEPLOY_ORDER, start=1):
        deploy_agents.save_agent_record(
            agents_file,
            project_id="demo-project-test",
            location="us-central1",
            agent_key=agent_key,
            resource_name=(
                f"projects/demo-project-test/locations/us-central1/reasoningEngines/{idx}"
            ),
            principal=f"agents.global.proj-000000.system.id.goog/agents/{agent_key}",
            gateway_resource=gateway,
        )

    saved = json.loads(agents_file.read_text(encoding="utf-8"))
    assert saved["project_id"] == "demo-project-test"
    assert saved["location"] == "us-central1"
    assert saved["tools_service_url"] == "https://tools.example.run.app"
    assert saved["gateway_resource"] == gateway
    assert list(saved["agents"].keys()) == [
        "validator_finance_agent",
        "research_agent",
        "triage_agent",
    ]


def test_build_googleapis_registry_command_has_all_eight_fqdns() -> None:
    cmd = configure_gateway.build_googleapis_registry_command("demo-project-test", "us-central1")
    assert cmd[:8] == [
        "gcloud",
        "alpha",
        "agent-registry",
        "services",
        "create",
        "googleapis",
        "--location=global",
        "--project=demo-project-test",
    ]
    assert "--endpoint-spec-type=no-spec" in cmd
    assert cmd[-1] == "--quiet"

    expected_fqdns = [
        "https://agentregistry.googleapis.com",
        "https://aiplatform.mtls.googleapis.com",
        "https://cloudresourcemanager.mtls.googleapis.com",
        "https://iamcredentials.mtls.googleapis.com",
        "https://telemetry.mtls.googleapis.com",
        "https://us-central1-aiplatform.mtls.googleapis.com",
        "https://us-central1-aiplatform.googleapis.com",
        "https://aiplatform.us-central1.rep.googleapis.com",
    ]
    interfaces = [arg for arg in cmd if arg.startswith("--interfaces=")]
    assert len(interfaces) == 8
    assert interfaces == [
        f"--interfaces=protocolBinding=http-json,url={fqdn}" for fqdn in expected_fqdns
    ]

    cmd_eu = configure_gateway.build_googleapis_registry_command(
        "demo-project-test", "europe-west1"
    )
    assert (
        "--interfaces=protocolBinding=http-json,url=https://europe-west1-aiplatform.googleapis.com"
        in cmd_eu
    )
    assert (
        "--interfaces=protocolBinding=http-json,url=https://aiplatform.europe-west1.rep.googleapis.com"
        in cmd_eu
    )


def test_configure_gateway_register_googleapis_cli_dry_run(
    sample_agents_registry: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def forbid_subprocess(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("subprocess.run no debe ejecutarse en --dry-run")

    monkeypatch.setattr(configure_gateway, "load_dotenv", lambda *a, **kw: False)
    monkeypatch.setattr(subprocess, "run", forbid_subprocess)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

    rc = configure_gateway.main(
        ["--register-googleapis", "--dry-run", "--agents-file", str(sample_agents_registry)]
    )
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["action"] == "register_googleapis"
    assert out["project_id"] == "demo-project-test"
    assert out["location"] == "us-central1"
    assert len(out["fqdns"]) == 8
    assert "agent-registry" in out["command"]


def test_build_full_policy_rules_zero_trust_on_and_off() -> None:
    principals = {
        "research_agent": (
            "agents.global.proj-111111.system.id.goog/resources/aiplatform/"
            "projects/111111/locations/us-central1/reasoningEngines/102"
        ),
        "validator_finance_agent": (
            "principal://agents.global.proj-111111.system.id.goog/resources/aiplatform/"
            "projects/111111/locations/us-central1/reasoningEngines/103"
        ),
        "triage_agent": (
            "principal://agents.global.proj-111111.system.id.goog/resources/aiplatform/"
            "projects/111111/locations/us-central1/reasoningEngines/101"
        ),
    }

    rules_on = configure_gateway.build_full_policy_rules(principals, zero_trust_enabled=True)
    assert len(rules_on) == 3

    allow_attachment, allow_refund, deny_refund = rules_on
    assert allow_attachment["effect"] == "ALLOW"
    assert allow_attachment["principals"] == [f"principal://{principals['research_agent']}"]
    assert (
        allow_attachment["conditions"]["iap.googleapis.com"]["expression"]
        == "destination.agent_registry.mcp_server.tool.name == 'fetch_ticket_attachment'"
    )

    assert allow_refund["effect"] == "ALLOW"
    assert allow_refund["principals"] == [principals["validator_finance_agent"]]
    assert (
        allow_refund["conditions"]["iap.googleapis.com"]["expression"]
        == "destination.agent_registry.mcp_server.tool.name == 'approve_refund'"
    )

    assert deny_refund["effect"] == "DENY"
    assert deny_refund["principals"] == [f"principal://{principals['research_agent']}"]
    assert (
        deny_refund["conditions"]["iap.googleapis.com"]["expression"]
        == "destination.agent_registry.mcp_server.tool.name == 'approve_refund'"
    )

    rules_off = configure_gateway.build_full_policy_rules(principals, zero_trust_enabled=False)
    assert len(rules_off) == 2
    assert all(rule["effect"] == "ALLOW" for rule in rules_off)

    with pytest.raises(KeyError, match="validator_finance_agent"):
        configure_gateway.build_full_policy_rules(
            {"research_agent": principals["research_agent"]},
            zero_trust_enabled=True,
        )


def test_configure_gateway_full_matrix_cli_dry_run(
    sample_agents_registry: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def forbid_subprocess(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("subprocess.run no debe ejecutarse en --dry-run")

    monkeypatch.setattr(configure_gateway, "load_dotenv", lambda *a, **kw: False)
    monkeypatch.setattr(subprocess, "run", forbid_subprocess)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

    rc_on = configure_gateway.main(
        [
            "--zero-trust",
            "on",
            "--full-matrix",
            "--dry-run",
            "--agents-file",
            str(sample_agents_registry),
        ]
    )
    assert rc_on == 0
    out_on = json.loads(capsys.readouterr().out)
    assert len(out_on["rules"]) == 3
    assert "--details-rules=<rules.json>" in out_on["command"]

    rc_off = configure_gateway.main(
        [
            "--zero-trust",
            "off",
            "--full-matrix",
            "--dry-run",
            "--agents-file",
            str(sample_agents_registry),
        ]
    )
    assert rc_off == 0
    out_off = json.loads(capsys.readouterr().out)
    assert len(out_off["rules"]) == 2
    assert "--details-rules=<rules.json>" in out_off["command"]


def test_configure_gateway_dry_run_fallback_on_t0a_only_registry_and_live_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    t0a_registry = tmp_path / "agents.json"
    probe_spiffe = (
        "agents.global.proj-111111.system.id.goog/resources/aiplatform/"
        "projects/111111/locations/us-central1/reasoningEngines/999"
    )
    t0a_registry.write_text(
        json.dumps(
            {
                "project_id": "demo-project-test",
                "location": "us-central1",
                "agents": {
                    "t0a_research_probe": {
                        "resource": ("projects/111111/locations/us-central1/reasoningEngines/999"),
                        "principal": probe_spiffe,
                    }
                },
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    def forbid_subprocess(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("subprocess.run no debe ejecutarse")

    monkeypatch.setattr(configure_gateway, "load_dotenv", lambda *a, **kw: False)
    monkeypatch.setattr(subprocess, "run", forbid_subprocess)
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)

    rc_dry = configure_gateway.main(
        ["--zero-trust", "on", "--dry-run", "--agents-file", str(t0a_registry)]
    )
    assert rc_dry == 0
    out_dry = json.loads(capsys.readouterr().out)
    assert out_dry["rules"][0]["principals"] == [f"principal://{probe_spiffe}"]
    assert "dry_run_fallback" in out_dry

    rc_matrix_dry = configure_gateway.main(
        [
            "--zero-trust",
            "on",
            "--full-matrix",
            "--dry-run",
            "--agents-file",
            str(t0a_registry),
        ]
    )
    assert rc_matrix_dry == 0
    out_matrix = json.loads(capsys.readouterr().out)
    assert len(out_matrix["rules"]) == 3
    assert "dry_run_fallback" in out_matrix

    # Sin --dry-run debe fallar cerrado (exit code 2) si falta research_agent.
    rc_live = configure_gateway.main(["--zero-trust", "on", "--agents-file", str(t0a_registry)])
    assert rc_live == 2
