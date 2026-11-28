#!/usr/bin/env python3
"""Despliega el servidor MCP de tools/ en Cloud Run sin acceso público."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from config import Settings

DEFAULT_SERVICE_NAME = "devfest-tools-mcp"


def build_deploy_command(
    *,
    service_name: str,
    source_dir: Path,
    project_id: str,
    region: str,
) -> list[str]:
    return [
        "gcloud",
        "run",
        "deploy",
        service_name,
        f"--source={source_dir}",
        f"--region={region}",
        f"--project={project_id}",
        "--no-allow-unauthenticated",
        "--memory=512Mi",
        "--cpu=1",
        "--min-instances=0",
        "--max-instances=2",
        "--quiet",
    ]


def verify_mcp_tools_list(service_url: str, id_token: str) -> list[str]:
    mcp_url = f"{service_url.rstrip('/')}/mcp/"
    if not mcp_url.startswith("https://"):
        raise RuntimeError(f"URL no segura: {mcp_url!r}")
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}).encode(
        "utf-8"
    )
    req = urllib.request.Request(  # noqa: S310
        mcp_url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {id_token}",
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            payload: Any = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"MCP tools/list falló con HTTP {exc.code}: {exc.reason}") from exc

    tools = payload.get("result", {}).get("tools", [])
    return [str(t["name"]) for t in tools if isinstance(t, dict) and "name" in t]


def update_agents_registry(path: Path, *, project_id: str, location: str, tools_url: str) -> None:
    data: dict[str, Any] = {}
    if path.exists():
        loaded = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded
    data["project_id"] = project_id
    data["location"] = location
    data["tools_service_url"] = tools_url
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Despliega tools/ como servidor MCP en Cloud Run.")
    parser.add_argument("--service-name", default=DEFAULT_SERVICE_NAME)
    parser.add_argument("--dry-run", action="store_true", help="Muestra el comando sin ejecutar.")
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

    gcloud = shutil.which("gcloud") or "gcloud"
    cmd = build_deploy_command(
        service_name=args.service_name,
        source_dir=repo_root / "tools",
        project_id=settings.project_id,
        region=settings.location,
    )
    cmd[0] = gcloud
    if args.dry_run:
        print(f"[dry-run] {' '.join(cmd)}")
        return 0

    subprocess.run(cmd, check=True)  # noqa: S603
    url_proc = subprocess.run(  # noqa: S603
        [
            gcloud,
            "run",
            "services",
            "describe",
            args.service_name,
            f"--region={settings.location}",
            f"--project={settings.project_id}",
            "--format=value(status.url)",
            "--quiet",
        ],
        check=True,
        text=True,
        capture_output=True,
    )
    service_url = url_proc.stdout.strip()
    if not service_url:
        print("Error: no se pudo leer status.url del servicio Cloud Run.", file=sys.stderr)
        return 2

    token_proc = subprocess.run(  # noqa: S603
        [gcloud, "auth", "print-identity-token", "--quiet"],
        check=True,
        text=True,
        capture_output=True,
    )
    tool_names = verify_mcp_tools_list(service_url, token_proc.stdout.strip())
    update_agents_registry(
        repo_root / settings.agents_registry_path,
        project_id=settings.project_id,
        location=settings.location,
        tools_url=service_url,
    )
    print(json.dumps({"tools_service_url": service_url, "mcp_tools": tool_names}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
