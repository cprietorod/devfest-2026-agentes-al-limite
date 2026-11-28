#!/usr/bin/env python3
"""Despliega agentes ADK en Agent Runtime con AGENT_IDENTITY.

Soporta dos modos:
- ``--mode t0a``: despliega un único agente mínimo de verificación (``t0a_research_probe``)
  para confirmar ``AGENT_IDENTITY`` y leer su principal SPIFFE.
- ``--mode full``: despliega los 3 agentes en orden de dependencia
  (``validator_finance_agent`` -> ``research_agent`` -> ``triage_agent``), con
  ``AGENT_IDENTITY``, enlace opcional a Agent Gateway (``agent_gateway_config``)
  y registro consolidado en ``deploy/agents.json``.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import vertexai
from dotenv import load_dotenv
from google.adk.agents import LlmAgent
from google.cloud import storage
from vertexai import types
from vertexai.agent_engines import AdkApp

from agents.research_agent import build_research_agent
from agents.triage_agent import build_triage_agent
from agents.validator_finance_agent import build_validator_agent
from config import Settings

DEFAULT_ADK_MAX_LLM_CALLS = "12"
DEFAULT_REQUIREMENTS: tuple[str, ...] = (
    "google-adk==2.15.0",
    "google-cloud-aiplatform[agent_engines]==2.10.0",
    "mcp==1.30.0",
    "httpx>=0.27",
    "python-dotenv>=1.0",
    "google-auth>=2.0",
    "pydantic>=2.0",
    "cloudpickle>=3.0",
)
DEFAULT_EXTRA_PACKAGES: tuple[str, ...] = (
    "agents",
    "tools",
    "telemetry",
    "config.py",
)

FULL_DEPLOY_ORDER: tuple[str, ...] = (
    "validator_finance_agent",
    "research_agent",
    "triage_agent",
)

AGENT_DISPLAY_NAMES: dict[str, str] = {
    "validator_finance_agent": "devfest26-validator-finance",
    "research_agent": "devfest26-research",
    "triage_agent": "devfest26-triage",
}


def ensure_staging_bucket(project_id: str, location: str) -> str:
    bucket_name = f"{project_id}-agent-staging"
    client = storage.Client(project=project_id)
    bucket = client.bucket(bucket_name)
    if not bucket.exists():
        bucket.create(location=location)
    return f"gs://{bucket_name}"


def build_t0a_probe_agent(model_name: str) -> LlmAgent:
    return LlmAgent(
        name="t0a_research_probe",
        model=model_name,
        description="Agente mínimo de T-0a para verificar AGENT_IDENTITY en Agent Runtime.",
        instruction="Responde brevemente 'ok' a cualquier consulta de verificación.",
    )


def build_agent_instance(
    agent_key: str,
    model_name: str,
    *,
    tools_service_url: str = "",
    invoker_sa: str = "",
) -> LlmAgent:
    """Construye la instancia ``LlmAgent`` correspondiente a ``agent_key``."""
    if agent_key == "validator_finance_agent":
        return build_validator_agent(
            model=model_name,
            tools_service_url=tools_service_url or None,
            invoker_sa=invoker_sa,
        )
    if agent_key == "research_agent":
        return build_research_agent(
            model=model_name,
            tools_service_url=tools_service_url or None,
            invoker_sa=invoker_sa,
        )
    if agent_key == "triage_agent":
        return build_triage_agent(model=model_name)
    raise ValueError(f"Agente desconocido para despliegue: {agent_key!r}")


def build_agent_gateway_config(gateway_resource: str) -> dict[str, Any]:
    """Construye el payload ``agent_gateway_config`` para tráfico saliente ``AGENT_TO_ANYWHERE``."""
    cleaned = gateway_resource.strip()
    if not cleaned:
        raise ValueError("gateway_resource no puede estar vacío.")
    parts = cleaned.split("/")
    if (
        len(parts) != 6
        or parts[0] != "projects"
        or parts[2] != "locations"
        or parts[4] != "agentGateways"
        or not all(parts)
    ):
        raise ValueError(
            "gateway_resource debe tener el formato "
            "'projects/{project_id}/locations/{location}/agentGateways/{gateway_id}', "
            f"recibido: {gateway_resource!r}"
        )
    return {
        "agent_to_anywhere_config": {
            "agent_gateway": cleaned,
        }
    }


def load_agents_registry(path: Path) -> dict[str, Any]:
    """Lee ``deploy/agents.json`` si existe y devuelve un diccionario seguro."""
    if not path.exists():
        return {}
    loaded = json.loads(path.read_text(encoding="utf-8"))
    return loaded if isinstance(loaded, dict) else {}


def build_deploy_config(
    *,
    display_name: str,
    staging_bucket: str,
    env_vars: Mapping[str, str],
    gateway_resource: str = "",
    requirements: Sequence[str] = DEFAULT_REQUIREMENTS,
    extra_packages: Sequence[str] = (),
) -> dict[str, Any]:
    """Construye la configuración compatible con ``client.agent_engines.create``."""
    cfg: dict[str, Any] = {
        "display_name": display_name,
        "staging_bucket": staging_bucket,
        "identity_type": types.IdentityType.AGENT_IDENTITY,
        "requirements": list(requirements),
        "env_vars": dict(env_vars),
    }
    if extra_packages:
        cfg["extra_packages"] = list(extra_packages)
    if gateway_resource.strip():
        cfg["agent_gateway_config"] = build_agent_gateway_config(gateway_resource)
    return cfg


def build_full_deploy_plan(
    *,
    project_id: str,
    model_name: str,
    tools_service_url: str = "",
    mcp_invoker_sa: str = "",
    gateway_resource: str = "",
    adk_max_llm_calls: str = DEFAULT_ADK_MAX_LLM_CALLS,
) -> list[dict[str, Any]]:
    """Genera el plan ordenado de despliegue para los 3 agentes del nivel 1."""
    if not project_id.strip():
        raise ValueError("project_id no puede estar vacío.")

    staging_bucket = f"gs://{project_id}-agent-staging"
    base_env: dict[str, str] = {
        "ADK_MAX_LLM_CALLS": str(adk_max_llm_calls),
        "GOOGLE_GENAI_USE_ENTERPRISE": "1",
        "GOOGLE_CLOUD_LOCATION": "global",
        "TOOLS_SERVICE_URL": tools_service_url.strip(),
        "MCP_INVOKER_SA": mcp_invoker_sa.strip(),
        "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
    }

    plan: list[dict[str, Any]] = []
    for agent_key in FULL_DEPLOY_ORDER:
        display_name = AGENT_DISPLAY_NAMES[agent_key]
        cfg = build_deploy_config(
            display_name=display_name,
            staging_bucket=staging_bucket,
            env_vars=base_env,
            gateway_resource=gateway_resource,
            extra_packages=DEFAULT_EXTRA_PACKAGES,
        )
        plan.append(
            {
                "agent_key": agent_key,
                "display_name": display_name,
                "model": model_name,
                "config": cfg,
            }
        )
    return plan


def _serialize_config_for_preview(cfg: Mapping[str, Any]) -> dict[str, Any]:
    preview = dict(cfg)
    identity = preview.get("identity_type")
    if isinstance(identity, types.IdentityType):
        preview["identity_type"] = identity.value
    return preview


def save_agent_record(
    path: Path,
    *,
    project_id: str,
    location: str,
    agent_key: str,
    resource_name: str,
    principal: str,
    gateway_resource: str | None = None,
) -> None:
    data = load_agents_registry(path)
    data["project_id"] = project_id
    data["location"] = location
    if gateway_resource is not None and gateway_resource.strip():
        data["gateway_resource"] = gateway_resource.strip()
    agents = data.setdefault("agents", {})
    agents[agent_key] = {
        "resource": resource_name,
        "principal": principal,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Despliega agentes ADK con AGENT_IDENTITY.")
    parser.add_argument(
        "--mode",
        choices=("t0a", "full"),
        default="t0a",
        help="Modo de despliegue (t0a: 1 agente de sonda; full: los 3 agentes en orden).",
    )
    parser.add_argument(
        "--gateway-resource",
        default="",
        help=(
            "Recurso Agent Gateway opcional para enlazar agent_gateway_config "
            "(projects/{project}/locations/{location}/agentGateways/{gateway})."
        ),
    )
    parser.add_argument(
        "--mcp-invoker-sa",
        default="",
        help="Service Account para impersonación OIDC hacia Cloud Run MCP (BKI 21).",
    )
    parser.add_argument(
        "--agents-file",
        type=Path,
        default=None,
        help="Ruta alternativa a deploy/agents.json.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Muestra configuración sin crear.")
    return parser.parse_args(argv)


def _resolve_path(repo_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else repo_root / path


def _extract_remote_identity(remote_app: Any) -> tuple[str, str]:
    api_resource = getattr(remote_app, "api_resource", None)
    resource_name = str(getattr(api_resource, "name", "") or "")
    spec = getattr(api_resource, "spec", None)
    principal = str(getattr(spec, "effective_identity", "") or "")
    return resource_name, principal


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    args = parse_args(argv)
    settings = Settings.from_mode("vulnerable")
    if not settings.project_id:
        print("Error: define GOOGLE_CLOUD_PROJECT en .env o entorno.", file=sys.stderr)
        return 2

    registry_path = _resolve_path(
        repo_root,
        args.agents_file if args.agents_file is not None else settings.agents_registry_path,
    )
    adk_max_llm_calls = os.environ.get("ADK_MAX_LLM_CALLS", DEFAULT_ADK_MAX_LLM_CALLS).strip() or (
        DEFAULT_ADK_MAX_LLM_CALLS
    )

    if args.mode == "t0a":
        staging_bucket = f"gs://{settings.project_id}-agent-staging"
        deploy_cfg = build_deploy_config(
            display_name="devfest26-t0a-probe",
            staging_bucket=staging_bucket,
            env_vars={
                "ADK_MAX_LLM_CALLS": adk_max_llm_calls,
                "GOOGLE_GENAI_USE_ENTERPRISE": "1",
                "GOOGLE_CLOUD_LOCATION": "global",
                "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
            },
        )
        if args.dry_run:
            preview = {
                **_serialize_config_for_preview(deploy_cfg),
                "model": settings.model_name,
            }
            print(json.dumps(preview, indent=2, ensure_ascii=False))
            return 0

        ensure_staging_bucket(settings.project_id, settings.location)
        client = vertexai.Client(
            project=settings.project_id,
            location=settings.location,
            http_options={"api_version": "v1beta1"},
        )
        app = AdkApp(agent=build_t0a_probe_agent(settings.model_name))
        remote_app = client.agent_engines.create(agent=app, config=deploy_cfg)
        resource_name, principal = _extract_remote_identity(remote_app)

        save_agent_record(
            registry_path,
            project_id=settings.project_id,
            location=settings.location,
            agent_key="t0a_research_probe",
            resource_name=resource_name,
            principal=principal,
        )
        print(
            json.dumps(
                {
                    "agent": "t0a_research_probe",
                    "resource": resource_name,
                    "effective_identity": principal,
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    registry_data = load_agents_registry(registry_path)
    tools_service_url = (
        str(registry_data.get("tools_service_url", "")).strip() or settings.tools_service_url
    )
    mcp_invoker_sa = (
        args.mcp_invoker_sa.strip()
        or os.environ.get("MCP_INVOKER_SA", "").strip()
        or str(registry_data.get("mcp_invoker_sa", "")).strip()
    )
    gateway_resource = (
        args.gateway_resource.strip() or str(registry_data.get("gateway_resource", "")).strip()
    )

    try:
        plan = build_full_deploy_plan(
            project_id=settings.project_id,
            model_name=settings.model_name,
            tools_service_url=tools_service_url,
            mcp_invoker_sa=mcp_invoker_sa,
            gateway_resource=gateway_resource,
            adk_max_llm_calls=adk_max_llm_calls,
        )
    except ValueError as exc:
        print(f"Error en configuración de despliegue: {exc}", file=sys.stderr)
        return 2

    if args.dry_run:
        output = {
            "mode": "full",
            "project_id": settings.project_id,
            "location": settings.location,
            "gateway_resource": gateway_resource,
            "deploy_order": [step["agent_key"] for step in plan],
            "agents": [
                {
                    "agent_key": step["agent_key"],
                    "display_name": step["display_name"],
                    "model": step["model"],
                    "config": _serialize_config_for_preview(step["config"]),
                }
                for step in plan
            ],
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
        return 0

    ensure_staging_bucket(settings.project_id, settings.location)
    client = vertexai.Client(
        project=settings.project_id,
        location=settings.location,
        http_options={"api_version": "v1beta1"},
    )

    deployed: dict[str, dict[str, str]] = {}
    for step in plan:
        agent_key = str(step["agent_key"])
        cfg = dict(step["config"])
        env_vars = dict(cfg["env_vars"])
        if agent_key == "triage_agent":
            if "validator_finance_agent" in deployed:
                env_vars["AGENT_VALIDATOR_RESOURCE"] = deployed["validator_finance_agent"][
                    "resource"
                ]
            if "research_agent" in deployed:
                env_vars["AGENT_RESEARCH_RESOURCE"] = deployed["research_agent"]["resource"]
        cfg["env_vars"] = env_vars

        app = AdkApp(
            agent=build_agent_instance(
                agent_key,
                settings.model_name,
                tools_service_url=tools_service_url,
                invoker_sa=mcp_invoker_sa,
            )
        )
        remote_app = client.agent_engines.create(agent=app, config=cfg)
        resource_name, principal = _extract_remote_identity(remote_app)
        deployed[agent_key] = {
            "resource": resource_name,
            "effective_identity": principal,
        }
        save_agent_record(
            registry_path,
            project_id=settings.project_id,
            location=settings.location,
            agent_key=agent_key,
            resource_name=resource_name,
            principal=principal,
            gateway_resource=gateway_resource or None,
        )

    print(
        json.dumps(
            {
                "mode": "full",
                "gateway_resource": gateway_resource,
                "agents": deployed,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
