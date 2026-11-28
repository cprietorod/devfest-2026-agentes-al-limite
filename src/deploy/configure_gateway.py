#!/usr/bin/env python3
"""Configura Agent Registry (Google APIs) y políticas Zero Trust en IAM Access Policies."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from config import DEFAULT_LOCATION, Settings

DEFAULT_AGENTS_FILE = Path("deploy/agents.json")
DEFAULT_POLICY_ID = "devfest26-zero-trust"
DEFAULT_POLICY_LOCATION = "global"
DEFAULT_AGENT_KEY = "research_agent"
DEFAULT_GOOGLEAPIS_SERVICE_ID = "googleapis"

EGRESS_PERMISSION = "iap.googleapis.com/resources.egressViaIAP"
ALLOW_ATTACHMENT_TITLE = "Allow fetch_ticket_attachment"
ALLOW_ATTACHMENT_CEL = (
    "destination.agent_registry.mcp_server.tool.name == 'fetch_ticket_attachment'"
)
ALLOW_REFUND_TITLE = "Allow approve_refund"
ALLOW_REFUND_CEL = "destination.agent_registry.mcp_server.tool.name == 'approve_refund'"
DENY_REFUND_TITLE = "Deny approve_refund"
DENY_REFUND_CEL = "destination.agent_registry.mcp_server.tool.name == 'approve_refund'"


def format_iam_principal(principal: str) -> str:
    """Normaliza un principal SPIFFE al formato aceptado por IAM Access Policies."""
    cleaned = principal.strip()
    if not cleaned:
        raise ValueError("El principal SPIFFE no puede estar vacío.")
    if cleaned.startswith(("principal://", "principalSet://", "user:", "serviceAccount:")):
        return cleaned
    return f"principal://{cleaned}"


def load_agent_principals(agents_file: Path) -> tuple[str, dict[str, str]]:
    """Lee `(project_id, {agent_key: principal})` desde `deploy/agents.json`."""
    if not agents_file.exists():
        raise FileNotFoundError(f"No existe el archivo de registro de agentes: {agents_file}")
    data: Any = json.loads(agents_file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Formato inválido en {agents_file}: se esperaba un objeto JSON.")

    project_id = str(data.get("project_id", "")).strip()
    agents = data.get("agents")
    if not isinstance(agents, dict):
        raise ValueError(f"El archivo {agents_file} no contiene un objeto 'agents' válido.")

    principals: dict[str, str] = {}
    for key, entry in agents.items():
        if isinstance(entry, dict):
            principal = str(entry.get("principal", "")).strip()
            if principal:
                principals[str(key)] = principal
    return project_id, principals


def load_research_principal(
    agents_file: Path,
    *,
    agent_key: str = DEFAULT_AGENT_KEY,
) -> tuple[str, str]:
    """Lee `(project_id, principal)` desde `deploy/agents.json` para el agente objetivo."""
    if not agents_file.exists():
        raise FileNotFoundError(f"No existe el archivo de registro de agentes: {agents_file}")
    data: Any = json.loads(agents_file.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Formato inválido en {agents_file}: se esperaba un objeto JSON.")

    project_id = str(data.get("project_id", "")).strip()
    agents = data.get("agents")
    if not isinstance(agents, dict) or agent_key not in agents:
        raise KeyError(f"No se encontró el agente {agent_key!r} en {agents_file}.")
    entry = agents[agent_key]
    if not isinstance(entry, dict) or not str(entry.get("principal", "")).strip():
        raise ValueError(f"El agente {agent_key!r} en {agents_file} no tiene 'principal'.")
    return project_id, str(entry["principal"]).strip()


def build_googleapis_fqdns(location: str) -> list[str]:
    """Devuelve los 8 FQDNs consolidados de Google APIs para evitar bloqueos 498 en ENFORCED."""
    region = location.strip()
    if not region:
        raise ValueError("location no puede estar vacío.")
    return [
        "https://agentregistry.googleapis.com",
        "https://aiplatform.mtls.googleapis.com",
        "https://cloudresourcemanager.mtls.googleapis.com",
        "https://iamcredentials.mtls.googleapis.com",
        "https://telemetry.mtls.googleapis.com",
        f"https://{region}-aiplatform.mtls.googleapis.com",
        f"https://{region}-aiplatform.googleapis.com",
        f"https://aiplatform.{region}.rep.googleapis.com",
    ]


def build_googleapis_registry_command(
    project_id: str,
    location: str = DEFAULT_LOCATION,
    *,
    service_id: str = DEFAULT_GOOGLEAPIS_SERVICE_ID,
    registry_location: str = DEFAULT_POLICY_LOCATION,
    gcloud_bin: str = "gcloud",
) -> list[str]:
    """Construye el comando `gcloud alpha agent-registry services create googleapis ...`."""
    cleaned_project = project_id.strip()
    if not cleaned_project:
        raise ValueError("project_id no puede estar vacío.")
    fqdns = build_googleapis_fqdns(location)
    cmd = [
        gcloud_bin,
        "alpha",
        "agent-registry",
        "services",
        "create",
        service_id,
        f"--location={registry_location}",
        f"--project={cleaned_project}",
        "--display-name=Google APIs (consolidated)",
        "--endpoint-spec-type=no-spec",
    ]
    for fqdn in fqdns:
        cmd.append(f"--interfaces=protocolBinding=http-json,url={fqdn}")
    cmd.append("--quiet")
    return cmd


def build_zero_trust_rules(
    principal: str,
    *,
    zero_trust_enabled: bool,
) -> list[dict[str, Any]]:
    """Construye la lista de reglas `details.rules` para la IAM Access Policy."""
    if not zero_trust_enabled:
        return []
    return [
        {
            "description": "Deny research_agent from calling approve_refund via Agent Gateway",
            "effect": "DENY",
            "principals": [format_iam_principal(principal)],
            "operation": {
                "permissions": [EGRESS_PERMISSION],
            },
            "conditions": {
                "iap.googleapis.com": {
                    "title": DENY_REFUND_TITLE,
                    "expression": DENY_REFUND_CEL,
                }
            },
        }
    ]


def build_full_policy_rules(
    principals: Mapping[str, str],
    zero_trust_enabled: bool,
) -> list[dict[str, Any]]:
    """Construye la matriz completa de reglas ALLOW/DENY para los 3 agentes.

    - ALLOW ``fetch_ticket_attachment`` para ``research_agent``.
    - ALLOW ``approve_refund`` para ``validator_finance_agent``.
    - Cuando ``zero_trust_enabled=True``, añade DENY ``approve_refund`` para ``research_agent``.
    """
    required_agents = ("research_agent", "validator_finance_agent")
    missing = [key for key in required_agents if not str(principals.get(key, "")).strip()]
    if missing:
        raise KeyError(
            f"Faltan principales SPIFFE requeridos para la matriz completa: {', '.join(missing)}"
        )

    research_principal = format_iam_principal(principals["research_agent"])
    validator_principal = format_iam_principal(principals["validator_finance_agent"])

    rules: list[dict[str, Any]] = [
        {
            "description": (
                "Allow research_agent to call fetch_ticket_attachment via Agent Gateway"
            ),
            "effect": "ALLOW",
            "principals": [research_principal],
            "operation": {
                "permissions": [EGRESS_PERMISSION],
            },
            "conditions": {
                "iap.googleapis.com": {
                    "title": ALLOW_ATTACHMENT_TITLE,
                    "expression": ALLOW_ATTACHMENT_CEL,
                }
            },
        },
        {
            "description": (
                "Allow validator_finance_agent to call approve_refund via Agent Gateway"
            ),
            "effect": "ALLOW",
            "principals": [validator_principal],
            "operation": {
                "permissions": [EGRESS_PERMISSION],
            },
            "conditions": {
                "iap.googleapis.com": {
                    "title": ALLOW_REFUND_TITLE,
                    "expression": ALLOW_REFUND_CEL,
                }
            },
        },
    ]

    if zero_trust_enabled:
        rules.extend(build_zero_trust_rules(principals["research_agent"], zero_trust_enabled=True))
    return rules


def build_policy_command(
    *,
    project_id: str,
    policy_id: str = DEFAULT_POLICY_ID,
    action: str = "update",
    zero_trust_enabled: bool | None = None,
    rules_file: Path | None = None,
    location: str = DEFAULT_POLICY_LOCATION,
    gcloud_bin: str = "gcloud",
) -> list[str]:
    """Construye el comando exacto `gcloud beta iam access-policies ...`."""
    if not project_id.strip():
        raise ValueError("project_id no puede estar vacío.")
    if action not in {"create", "update", "describe"}:
        raise ValueError(f"Acción no soportada: {action!r}")

    cmd = [
        gcloud_bin,
        "beta",
        "iam",
        "access-policies",
        action,
        policy_id,
        f"--project={project_id}",
        f"--location={location}",
    ]
    if action == "describe":
        cmd.extend(["--format=json", "--quiet"])
        return cmd

    if zero_trust_enabled or rules_file is not None:
        if rules_file is None:
            raise ValueError("rules_file es obligatorio cuando zero_trust_enabled=True.")
        cmd.append(f"--details-rules={rules_file}")
    elif action == "update":
        cmd.append("--clear-details-rules")

    cmd.append("--quiet")
    return cmd


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Alterna la política Zero Trust en IAM Access Policies o registra Google APIs."
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--zero-trust",
        choices=("on", "off"),
        help="Activa (on) o desactiva (off) la regla DENY para approve_refund.",
    )
    mode.add_argument(
        "--status",
        action="store_true",
        help="Describe el estado actual de la política IAM Access Policy.",
    )
    mode.add_argument(
        "--register-googleapis",
        action="store_true",
        help="Registra el servicio consolidado googleapis en Agent Registry (previene 498).",
    )
    parser.add_argument(
        "--full-matrix",
        action="store_true",
        help="Usa la matriz completa de reglas ALLOW/DENY de 3 agentes con --zero-trust.",
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="Usa `create` en lugar de `update` al configurar la política.",
    )
    parser.add_argument(
        "--agents-file",
        type=Path,
        default=DEFAULT_AGENTS_FILE,
        help="Ruta a deploy/agents.json (por defecto: deploy/agents.json).",
    )
    parser.add_argument(
        "--policy-id",
        default=DEFAULT_POLICY_ID,
        help=f"Identificador de la Access Policy (por defecto: {DEFAULT_POLICY_ID}).",
    )
    parser.add_argument(
        "--location",
        default="",
        help="Región GCP para FQDNs regionales de --register-googleapis (ej. us-central1).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Imprime reglas y comando sin ejecutar llamadas a GCP.",
    )
    return parser.parse_args(argv)


def _resolve_path(repo_root: Path, path: Path) -> Path:
    return path if path.is_absolute() else repo_root / path


def _resolve_project_and_location(
    settings: Settings,
    agents_file: Path,
    location_override: str = "",
) -> tuple[str, str]:
    project_id = settings.project_id
    location = location_override.strip()
    if agents_file.exists():
        loaded = json.loads(agents_file.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            if not project_id:
                project_id = str(loaded.get("project_id", "")).strip()
            if not location:
                location = str(loaded.get("location", "")).strip()
    if not location:
        location = settings.location or DEFAULT_LOCATION
    return project_id, location


def _dry_run_placeholder_principal(agent_key: str) -> str:
    return (
        "principal://agents.global.proj-000000000000.system.id.goog/resources/aiplatform/"
        f"projects/000000000000/locations/{DEFAULT_LOCATION}/reasoningEngines/<{agent_key}>"
    )


def _load_dry_run_fallback_principals(agents_file: Path) -> tuple[str, dict[str, str]]:
    """Resuelve principales de respaldo SOLO para --dry-run (t0a_research_probe o placeholder)."""
    file_project_id = ""
    existing: dict[str, str] = {}
    if agents_file.exists():
        try:
            file_project_id, existing = load_agent_principals(agents_file)
        except (ValueError, json.JSONDecodeError):
            existing = {}

    research_principal = (
        existing.get("research_agent")
        or existing.get("t0a_research_probe")
        or _dry_run_placeholder_principal("research_agent")
    )
    validator_principal = existing.get("validator_finance_agent") or _dry_run_placeholder_principal(
        "validator_finance_agent"
    )
    triage_principal = existing.get("triage_agent") or _dry_run_placeholder_principal(
        "triage_agent"
    )
    return file_project_id, {
        "research_agent": research_principal,
        "validator_finance_agent": validator_principal,
        "triage_agent": triage_principal,
    }


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    args = parse_args(argv)
    settings = Settings.from_mode("vulnerable")
    agents_file = _resolve_path(repo_root, args.agents_file)
    gcloud = shutil.which("gcloud") or "gcloud"

    if args.register_googleapis:
        project_id, location = _resolve_project_and_location(settings, agents_file, args.location)
        if not project_id:
            print(
                "Error: define GOOGLE_CLOUD_PROJECT o project_id en agents.json.",
                file=sys.stderr,
            )
            return 2
        cmd = build_googleapis_registry_command(project_id, location, gcloud_bin=gcloud)
        if args.dry_run:
            print(
                json.dumps(
                    {
                        "action": "register_googleapis",
                        "project_id": project_id,
                        "location": location,
                        "fqdns": build_googleapis_fqdns(location),
                        "command": cmd,
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0
        subprocess.run(cmd, check=True)  # noqa: S603
        return 0

    if args.status:
        project_id, _ = _resolve_project_and_location(settings, agents_file)
        if not project_id:
            print(
                "Error: define GOOGLE_CLOUD_PROJECT o project_id en agents.json.",
                file=sys.stderr,
            )
            return 2
        cmd = build_policy_command(
            project_id=project_id,
            policy_id=args.policy_id,
            action="describe",
            gcloud_bin=gcloud,
        )
        if args.dry_run:
            print(json.dumps({"action": "describe", "command": cmd}, indent=2, ensure_ascii=False))
            return 0
        subprocess.run(cmd, check=True)  # noqa: S603
        return 0

    zero_trust_enabled = args.zero_trust == "on"
    file_project_id = ""
    fallback_note = ""
    try:
        if args.full_matrix:
            file_project_id, principals = load_agent_principals(agents_file)
            rules = build_full_policy_rules(principals, zero_trust_enabled=zero_trust_enabled)
        else:
            file_project_id, principal = load_research_principal(agents_file)
            rules = build_zero_trust_rules(principal, zero_trust_enabled=zero_trust_enabled)
    except (FileNotFoundError, KeyError, ValueError, json.JSONDecodeError) as exc:
        if not args.dry_run:
            print(f"Error leyendo {agents_file}: {exc}", file=sys.stderr)
            return 2
        file_project_id, fallback_principals = _load_dry_run_fallback_principals(agents_file)
        if args.full_matrix:
            rules = build_full_policy_rules(
                fallback_principals, zero_trust_enabled=zero_trust_enabled
            )
        else:
            rules = build_zero_trust_rules(
                fallback_principals["research_agent"], zero_trust_enabled=zero_trust_enabled
            )
        fallback_note = f"dry-run fallback: {exc} (usando principal t0a_research_probe/placeholder)"

    project_id = settings.project_id or file_project_id
    if not project_id:
        print("Error: define GOOGLE_CLOUD_PROJECT o project_id en agents.json.", file=sys.stderr)
        return 2

    action = "create" if args.create else "update"
    has_rules = bool(rules)

    if args.dry_run:
        placeholder = Path("<rules.json>") if has_rules else None
        cmd = build_policy_command(
            project_id=project_id,
            policy_id=args.policy_id,
            action=action,
            zero_trust_enabled=zero_trust_enabled,
            rules_file=placeholder,
            gcloud_bin=gcloud,
        )
        policy_resource = (
            f"projects/{project_id}/locations/{DEFAULT_POLICY_LOCATION}"
            f"/accessPolicies/{args.policy_id}"
        )
        preview: dict[str, Any] = {
            "zero_trust": args.zero_trust,
            "policy": policy_resource,
            "rules": rules,
            "command": cmd,
        }
        if fallback_note:
            preview["dry_run_fallback"] = fallback_note
        print(json.dumps(preview, indent=2, ensure_ascii=False))
        return 0

    if has_rules:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", encoding="utf-8", delete=True
        ) as handle:
            json.dump(rules, handle, indent=2, ensure_ascii=False)
            handle.flush()
            cmd = build_policy_command(
                project_id=project_id,
                policy_id=args.policy_id,
                action=action,
                zero_trust_enabled=zero_trust_enabled,
                rules_file=Path(handle.name),
                gcloud_bin=gcloud,
            )
            subprocess.run(cmd, check=True)  # noqa: S603
    else:
        cmd = build_policy_command(
            project_id=project_id,
            policy_id=args.policy_id,
            action=action,
            zero_trust_enabled=False,
            gcloud_bin=gcloud,
        )
        subprocess.run(cmd, check=True)  # noqa: S603

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
