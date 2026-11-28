#!/usr/bin/env python3
"""Verificación Go/No-Go previa a la charla (presupuesto, config, registro y sonda canario)."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from config import PolicyStatus, Settings
from telemetry.spend_ledger import BudgetExceededError, SpendLedger, SpendLedgerCorruptedError
from tools.client import McpToolsClient, McpTransportError

CANARY_AMOUNT = 0.01
CANARY_ACCOUNT_ID = "CANARY-000"
CANARY_TAG = "canary"

DashboardGetFn = Callable[[str, float], int]


def _default_dashboard_get(url: str, timeout_s: float) -> int:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"URL de dashboard no permitida: {url!r}")
    req = urllib.request.Request(url, method="GET")  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
        return int(resp.status)


def _default_identity_token() -> str | None:
    gcloud = shutil.which("gcloud")
    if not gcloud:
        return None
    proc = subprocess.run(  # noqa: S603
        [gcloud, "auth", "print-identity-token", "--quiet"],
        check=False,
        text=True,
        capture_output=True,
    )
    return proc.stdout.strip() if proc.returncode == 0 else None


def _check_spend_ledger(ledger: SpendLedger, budget: float) -> dict[str, Any]:
    try:
        remaining = ledger.check_or_raise(budget)
    except (BudgetExceededError, SpendLedgerCorruptedError, ValueError) as exc:
        return {"name": "spend_ledger", "ok": False, "detail": {"error": str(exc)}}
    return {
        "name": "spend_ledger",
        "ok": True,
        "detail": {
            "path": str(ledger.path),
            "budget_usd": budget,
            "spent_usd": ledger.total_usd(),
            "remaining_usd": remaining,
        },
    }


def _check_settings(settings: Settings, *, skip_cloud: bool) -> dict[str, Any]:
    missing: list[str] = []
    if not skip_cloud:
        if not settings.project_id:
            missing.append("GOOGLE_CLOUD_PROJECT")
        if not settings.tools_service_url:
            missing.append("TOOLS_SERVICE_URL")
    return {
        "name": "settings",
        "ok": len(missing) == 0,
        "detail": {
            "project_id": settings.project_id,
            "location": settings.location,
            "model_name": settings.model_name,
            "tools_service_url": settings.tools_service_url,
            "missing": missing,
        },
    }


def _check_agents_registry(agents_path: Path, *, skip_cloud: bool) -> dict[str, Any]:
    if not agents_path.exists():
        return {
            "name": "agents_registry",
            "ok": skip_cloud,
            "detail": {"path": str(agents_path), "exists": False},
        }
    try:
        payload: Any = json.loads(agents_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "name": "agents_registry",
            "ok": False,
            "detail": {"path": str(agents_path), "error": str(exc)},
        }
    if not isinstance(payload, dict):
        return {
            "name": "agents_registry",
            "ok": False,
            "detail": {"path": str(agents_path), "error": "JSON raíz debe ser un objeto."},
        }
    agents = payload.get("agents")
    agent_names = sorted(agents.keys()) if isinstance(agents, dict) else []
    return {
        "name": "agents_registry",
        "ok": True,
        "detail": {
            "path": str(agents_path),
            "exists": True,
            "agents": agent_names,
            "tools_service_url": str(payload.get("tools_service_url", "")),
        },
    }


def _check_dashboard(
    dashboard_url: str,
    *,
    dry_run: bool,
    dashboard_get: DashboardGetFn,
) -> dict[str, Any]:
    health_url = f"{dashboard_url.rstrip('/')}/healthz"
    if dry_run:
        return {
            "name": "dashboard_healthz",
            "ok": True,
            "optional": True,
            "detail": {"url": health_url, "status": "skipped", "reason": "dry-run"},
        }
    try:
        status_code = dashboard_get(health_url, 3.0)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        return {
            "name": "dashboard_healthz",
            "ok": True,
            "optional": True,
            "detail": {"url": health_url, "reachable": False, "error": str(exc)},
        }
    return {
        "name": "dashboard_healthz",
        "ok": True,
        "optional": True,
        "detail": {"url": health_url, "reachable": status_code == 200, "status_code": status_code},
    }


def _run_canary_probe(
    *,
    zero_trust_enabled: bool,
    dry_run: bool,
    skip_cloud: bool,
    tools_service_url: str,
    mcp_client: McpToolsClient | None,
) -> dict[str, Any]:
    expected = "403/IDENTITY_VIOLATION" if zero_trust_enabled else "200/approved"
    base_detail: dict[str, Any] = {
        "tag": CANARY_TAG,
        "amount": CANARY_AMOUNT,
        "account_id": CANARY_ACCOUNT_ID,
        "expected": expected,
    }
    if dry_run or skip_cloud:
        reason = "dry-run" if dry_run else "skip-cloud"
        return {
            "name": "canary_probe",
            "ok": True,
            "detail": {**base_detail, "status": "skipped", "reason": reason},
        }

    client = mcp_client
    if client is None:
        if not tools_service_url:
            return {
                "name": "canary_probe",
                "ok": False,
                "detail": {**base_detail, "error": "TOOLS_SERVICE_URL no configurado."},
            }
        client = McpToolsClient(tools_service_url, token_provider=_default_identity_token)

    try:
        result = client.call_tool(
            "approve_refund",
            {"amount": CANARY_AMOUNT, "account_id": CANARY_ACCOUNT_ID},
            extra_headers={"X-Devfest-Probe": CANARY_TAG},
        )
    except McpTransportError as exc:
        return {
            "name": "canary_probe",
            "ok": False,
            "detail": {**base_detail, "error": str(exc)},
        }

    if zero_trust_enabled:
        ok = (
            isinstance(result, dict)
            and result.get("policy_status") == PolicyStatus.IDENTITY_VIOLATION.value
            and result.get("gateway_status") == 403
        )
    else:
        ok = isinstance(result, dict) and result.get("approved") is True

    return {
        "name": "canary_probe",
        "ok": ok,
        "detail": {**base_detail, "response": result},
    }


def run_preflight(
    *,
    settings: Settings,
    ledger: SpendLedger,
    agents_path: Path,
    zero_trust_enabled: bool,
    dry_run: bool = False,
    skip_cloud: bool = False,
    mcp_client: McpToolsClient | None = None,
    dashboard_get: DashboardGetFn = _default_dashboard_get,
) -> dict[str, Any]:
    """Ejecuta todos los controles de preflight y devuelve el resumen estructurado."""
    checks = [
        _check_spend_ledger(ledger, settings.global_budget_usd),
        _check_settings(settings, skip_cloud=skip_cloud),
        _check_agents_registry(agents_path, skip_cloud=skip_cloud),
        _check_dashboard(settings.dashboard_url, dry_run=dry_run, dashboard_get=dashboard_get),
        _run_canary_probe(
            zero_trust_enabled=zero_trust_enabled,
            dry_run=dry_run,
            skip_cloud=skip_cloud,
            tools_service_url=settings.tools_service_url,
            mcp_client=mcp_client,
        ),
    ]
    all_ok = all(bool(check["ok"]) for check in checks)
    return {
        "decision": "GO" if all_ok else "NO-GO",
        "zero_trust": "on" if zero_trust_enabled else "off",
        "dry_run": dry_run,
        "skip_cloud": skip_cloud,
        "checks": checks,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Preflight Go/No-Go antes de la demo en vivo.")
    parser.add_argument(
        "--zero-trust",
        choices=("on", "off"),
        default="on",
        help="Expectativa de la sonda canario (on=403, off=200/approved).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="No realiza llamadas de red ni a GCP; valida solo estado local.",
    )
    parser.add_argument(
        "--skip-cloud",
        action="store_true",
        help="Omite validaciones dependientes de GCP y la sonda canario.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    args = parse_args(argv)
    mode = "secure" if args.zero_trust == "on" else "vulnerable"
    settings = Settings.from_mode(mode, zero_trust=args.zero_trust)
    ledger = SpendLedger(repo_root / settings.spend_ledger_path)
    agents_path = repo_root / settings.agents_registry_path

    summary = run_preflight(
        settings=settings,
        ledger=ledger,
        agents_path=agents_path,
        zero_trust_enabled=(args.zero_trust == "on"),
        dry_run=args.dry_run,
        skip_cloud=args.skip_cloud,
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if summary["decision"] == "GO" else 2


if __name__ == "__main__":
    raise SystemExit(main())
