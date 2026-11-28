#!/usr/bin/env python3
"""Despliega un agente A2A nativo en paralelo sin modificar los 3 agentes existentes."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import vertexai
from dotenv import load_dotenv

from agents.a2a_app import build_research_a2a_app
from config import Settings
from deploy_agents import (
    DEFAULT_ADK_MAX_LLM_CALLS,
    DEFAULT_EXTRA_PACKAGES,
    DEFAULT_REQUIREMENTS,
    _extract_remote_identity,
    build_deploy_config,
    ensure_staging_bucket,
    load_agents_registry,
    save_agent_record,
)

A2A_REQUIREMENTS: tuple[str, ...] = (
    *DEFAULT_REQUIREMENTS,
    "a2a-sdk==1.3.1",
)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Despliega research_agent como A2aAgent en paralelo."
    )
    parser.add_argument(
        "--gateway-resource",
        default="",
        help="Recurso Agent Gateway (projects/{project}/locations/{location}/agentGateways/{gw}).",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Muestra configuración sin desplegar."
    )
    return parser.parse_args(argv)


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

    registry_path = (
        settings.agents_registry_path
        if settings.agents_registry_path.is_absolute()
        else repo_root / settings.agents_registry_path
    )
    registry_data = load_agents_registry(registry_path)
    tools_service_url = (
        str(registry_data.get("tools_service_url", "")).strip() or settings.tools_service_url
    )
    mcp_invoker_sa = os.environ.get("MCP_INVOKER_SA", "").strip()
    gateway_resource = (
        args.gateway_resource.strip() or str(registry_data.get("gateway_resource", "")).strip()
    )

    cfg = build_deploy_config(
        display_name="devfest26-research-a2a",
        staging_bucket=f"gs://{settings.project_id}-agent-staging",
        env_vars={
            "ADK_MAX_LLM_CALLS": DEFAULT_ADK_MAX_LLM_CALLS,
            "GOOGLE_GENAI_USE_ENTERPRISE": "1",
            "GOOGLE_CLOUD_LOCATION": "global",
            "TOOLS_SERVICE_URL": tools_service_url,
            "MCP_INVOKER_SA": mcp_invoker_sa,
            "GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY": "true",
        },
        gateway_resource=gateway_resource,
        requirements=A2A_REQUIREMENTS,
        extra_packages=DEFAULT_EXTRA_PACKAGES,
    )

    if args.dry_run:
        preview = {**cfg, "identity_type": str(cfg["identity_type"])}
        print(json.dumps(preview, indent=2, ensure_ascii=False))
        return 0

    ensure_staging_bucket(settings.project_id, settings.location)
    client = vertexai.Client(
        project=settings.project_id,
        location=settings.location,
        http_options={"api_version": "v1beta1"},
    )
    app = build_research_a2a_app(
        model_name=settings.model_name,
        tools_service_url=tools_service_url,
        invoker_sa=mcp_invoker_sa,
    )
    remote_app = client.agent_engines.create(agent=app, config=cfg)
    resource_name, principal = _extract_remote_identity(remote_app)
    save_agent_record(
        registry_path,
        project_id=settings.project_id,
        location=settings.location,
        agent_key="research_agent_a2a",
        resource_name=resource_name,
        principal=principal,
        gateway_resource=gateway_resource or None,
    )
    print(
        json.dumps(
            {
                "agent": "research_agent_a2a",
                "resource": resource_name,
                "effective_identity": principal,
                "a2a_card_url": (
                    f"https://{settings.location}-aiplatform.googleapis.com/v1beta1/"
                    f"{resource_name}/a2a/v1/card"
                ),
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
