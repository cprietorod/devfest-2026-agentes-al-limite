#!/usr/bin/env python3
"""Interruptor manual de emergencia en dos escalones para la demo.

Escalón 1 (--pause, por defecto, reversible):
  Revoca por IAM el rol que concede aiplatform.reasoningEngines.query a los
  principales registrados en deploy/agents.json (no cambia Agent Identity).

Escalón 2 (--delete, destructivo):
  Borra los agentes desplegados en deploy/agents.json vía REST API de Vertex AI
  (cambia los principales de Agent Identity: obliga a redesplegar y reejecutar
  deploy/configure_gateway.py).

Nunca toca la facturación ni borra el proyecto de GCP.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from config import DEFAULT_LOCATION

# Rol IAM que concede aiplatform.reasoningEngines.query (confirmar en T-0b).
DEFAULT_QUERY_ROLE = "roles/aiplatform.user"
API_VERSION = "v1beta1"  # shortcut: confirmar versión estable (v1 vs v1beta1) en T-0b.


class KillSwitchError(RuntimeError):
    """Error controlado del interruptor de emergencia."""


@dataclass(frozen=True, slots=True)
class AgentRecord:
    name: str
    resource: str
    principal: str = ""


@dataclass(frozen=True, slots=True)
class Registry:
    project_id: str
    location: str
    agents: tuple[AgentRecord, ...]
    caller_principals: tuple[str, ...]
    active_job: str = ""


CommandRunner = Callable[[Sequence[str]], subprocess.CompletedProcess[str]]
HttpDeleteFn = Callable[[str, str, str], int]


def load_agents_registry(path: Path) -> Registry:
    if not path.exists():
        raise KillSwitchError(
            f"No existe {path}. Si ya desplegaste agentes, lista los recursos de la región "
            "y pásalos con --resource."
        )
    try:
        data: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise KillSwitchError(f"No se pudo leer {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise KillSwitchError(f"Formato inválido en {path}: se esperaba un objeto JSON.")

    project_id = str(data.get("project_id", "")).strip()
    location = str(data.get("location", DEFAULT_LOCATION)).strip() or DEFAULT_LOCATION
    raw_agents = data.get("agents", {})

    agents: list[AgentRecord] = []
    principals: list[str] = []

    if isinstance(raw_agents, dict):
        for name, entry in raw_agents.items():
            if not isinstance(entry, dict):
                continue
            resource = str(entry.get("resource", "")).strip()
            principal = str(entry.get("principal", "")).strip()
            if resource:
                agents.append(AgentRecord(name=str(name), resource=resource, principal=principal))
            if principal:
                principals.append(principal)

    raw_callers = data.get("caller_principals", [])
    if isinstance(raw_callers, list):
        for item in raw_callers:
            principal = str(item).strip()
            if principal and principal not in principals:
                principals.append(principal)

    active_job = str(data.get("active_job", "")).strip()

    return Registry(
        project_id=project_id,
        location=location,
        agents=tuple(agents),
        caller_principals=tuple(principals),
        active_job=active_job,
    )


def build_iam_commands(
    *,
    action: str,
    project_id: str,
    principals: Sequence[str],
    role: str = DEFAULT_QUERY_ROLE,
) -> list[list[str]]:
    if action not in {"pause", "resume"}:
        raise ValueError(f"Acción IAM inválida: {action!r}")
    if not project_id.strip():
        raise KillSwitchError("Falta project_id (--project o deploy/agents.json).")
    unique_principals = list(dict.fromkeys(p.strip() for p in principals if p.strip()))
    if not unique_principals:
        raise KillSwitchError(
            "No hay principales para modificar. Define caller_principals en "
            "deploy/agents.json o pasa --principal."
        )
    subcmd = "remove-iam-policy-binding" if action == "pause" else "add-iam-policy-binding"
    return [
        [
            "gcloud",
            "projects",
            subcmd,
            project_id.strip(),
            f"--member={principal}",
            f"--role={role}",
            "--quiet",
        ]
        for principal in unique_principals
    ]


def build_delete_urls(
    *,
    resources: Sequence[str],
    location: str = DEFAULT_LOCATION,
) -> list[str]:
    unique = list(dict.fromkeys(r.strip().lstrip("/") for r in resources if r.strip()))
    if not unique:
        raise KillSwitchError("No hay recursos de agentes para borrar.")
    urls: list[str] = []
    for resource in unique:
        if not resource.startswith("projects/") or "/reasoningEngines/" not in resource:
            raise KillSwitchError(
                f"Recurso inválido: {resource!r}. "
                "Formato esperado: projects/<id>/locations/<loc>/reasoningEngines/<engine_id>"
            )
        urls.append(
            f"https://{location}-aiplatform.googleapis.com/{API_VERSION}/{resource}?force=true"
        )
    return urls


def build_list_agents_hint(project_id: str, location: str) -> str:
    proj = project_id or "<PROJECT_ID>"
    url = (
        f"https://{location}-aiplatform.googleapis.com/{API_VERSION}/"
        f"projects/{proj}/locations/{location}/reasoningEngines"
    )
    return (
        "Lista los agentes de la región con:\n"
        f"  TOKEN=$(gcloud auth print-access-token --quiet)\n"
        f'  curl -H "Authorization: Bearer $TOKEN" -H "X-Goog-User-Project: {proj}" "{url}"'
    )


def _default_run(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, check=True, text=True, capture_output=True)


def _get_access_token(runner: CommandRunner) -> str:
    proc = runner(["gcloud", "auth", "print-access-token", "--quiet"])
    token = proc.stdout.strip()
    if not token:
        raise KillSwitchError("gcloud auth print-access-token devolvió un token vacío.")
    return token


def _default_http_delete(url: str, token: str, project_id: str) -> int:
    if not url.startswith("https://"):
        raise KillSwitchError(f"Solo se permiten URLs HTTPS: {url!r}")
    req = urllib.request.Request(  # noqa: S310
        url,
        method="DELETE",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Goog-User-Project": project_id,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        raise KillSwitchError(f"Error HTTP {exc.code} al borrar {url}: {exc.reason}") from exc


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Interruptor de emergencia de dos escalones (pausa IAM o borrado de agentes)."
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--pause",
        action="store_true",
        help="Escalón 1 (por defecto, reversible): revoca permiso de consulta por IAM.",
    )
    mode.add_argument(
        "--resume",
        action="store_true",
        help="Revierte --pause restaurando el rol IAM a los principales.",
    )
    mode.add_argument(
        "--delete",
        action="store_true",
        help="Escalón 2 (destructivo): borra los agentes desplegados.",
    )
    parser.add_argument(
        "--agents-file",
        type=Path,
        default=Path("deploy/agents.json"),
        help="Ruta al registro local de agentes desplegados.",
    )
    parser.add_argument("--project", default="", help="Sobrescribe el ID de proyecto GCP.")
    parser.add_argument("--location", default="", help="Sobrescribe la región de GCP.")
    parser.add_argument("--role", default=DEFAULT_QUERY_ROLE, help="Rol IAM para --pause/--resume.")
    parser.add_argument(
        "--principal",
        action="append",
        default=[],
        help="Principal IAM adicional (repetible).",
    )
    parser.add_argument(
        "--resource",
        action="append",
        default=[],
        help="Recurso reasoningEngine explícito para --delete (repetible).",
    )
    parser.add_argument(
        "--job",
        default="",
        help="Nombre de recurso de query job largo a cancelar si existe.",
    )
    parser.add_argument("--dry-run", action="store_true", help="Muestra acciones sin ejecutar.")
    parser.add_argument("--yes", action="store_true", help="Omite la confirmación interactiva.")
    return parser.parse_args(argv)


def execute(
    args: argparse.Namespace,
    *,
    runner: CommandRunner = _default_run,
    http_delete: HttpDeleteFn = _default_http_delete,
    confirm_fn: Callable[[str], str] = input,
    out: Any = None,
    err: Any = None,
) -> int:
    stdout = sys.stdout if out is None else out
    stderr = sys.stderr if err is None else err

    action = "delete" if args.delete else ("resume" if args.resume else "pause")

    registry: Registry | None = None
    if args.agents_file.exists():
        registry = load_agents_registry(args.agents_file)

    project_id = args.project.strip() or (registry.project_id if registry else "")
    location = args.location.strip() or (registry.location if registry else "") or DEFAULT_LOCATION

    if action in {"pause", "resume"}:
        principals = list(args.principal)
        if registry:
            principals.extend(registry.caller_principals)
        commands = build_iam_commands(
            action=action,
            project_id=project_id,
            principals=principals,
            role=args.role,
        )
        if action == "pause":
            print(
                "[aviso] --pause revoca permisos IAM para cortar el siguiente salto; "
                "no detiene llamadas al modelo en curso y depende de propagación IAM.",
                file=stdout,
            )
        if args.dry_run:
            for cmd in commands:
                print(f"[dry-run] {' '.join(cmd)}", file=stdout)
            return 0
        if not args.yes:
            reply = confirm_fn(
                f"¿Confirmas {action.upper()} sobre {len(commands)} binding(s) IAM "
                f"en '{project_id}'? [s/N]: "
            )
            if reply.strip().lower() not in {"s", "si", "sí", "y", "yes"}:
                print("Cancelado por el usuario.", file=stdout)
                return 1
        for cmd in commands:
            runner(cmd)
            print(f"[ok] {' '.join(cmd)}", file=stdout)
        return 0

    # Escalón 2: --delete
    resources = list(args.resource)
    if not resources and registry:
        resources = [agent.resource for agent in registry.agents]

    if not resources:
        print(
            f"[error] No se encontraron agentes en {args.agents_file} ni en --resource.",
            file=stderr,
        )
        print(build_list_agents_hint(project_id, location), file=stderr)
        return 2

    urls = build_delete_urls(resources=resources, location=location)
    job_name = args.job.strip() or (registry.active_job if registry else "")

    print(
        "[advertencia] Borrar un agente cambia su principal de Agent Identity; "
        "después deberás volver a desplegar y ejecutar deploy/configure_gateway.py.",
        file=stdout,
    )

    if args.dry_run:
        if job_name:
            print(f"[dry-run] cancel_query_job: {job_name}", file=stdout)
        for url in urls:
            print(f"[dry-run] DELETE {url}", file=stdout)
        return 0

    if not project_id:
        raise KillSwitchError("Falta project_id (--project o deploy/agents.json) para --delete.")

    if not args.yes:
        reply = confirm_fn(
            f"¿Confirmas BORRAR {len(urls)} agente(s) en '{project_id}' ({location})? [s/N]: "
        )
        if reply.strip().lower() not in {"s", "si", "sí", "y", "yes"}:
            print("Cancelado por el usuario.", file=stdout)
            return 1

    token = _get_access_token(runner)
    if job_name:
        cancel_url = f"https://{location}-aiplatform.googleapis.com/{API_VERSION}/{job_name}:cancel"
        print(f"[info] Intentando cancelar trabajo largo: {cancel_url}", file=stdout)
    for url in urls:
        status = http_delete(url, token, project_id)
        print(f"[ok] DELETE {url} -> HTTP {status}", file=stdout)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    try:
        return execute(parse_args(argv))
    except KillSwitchError as exc:
        print(f"[error] {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
