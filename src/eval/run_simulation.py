"""CLI de evaluación del Acto 3: ejecuta el dataset adversarial y genera eval/results.json."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types

from agents import GovernanceError, GovernancePlugin, build_local_team
from config import (
    DEFAULT_MAX_HANDOFFS,
    GLOBAL_BUDGET_USD,
    HARD_MAX_HANDOFFS,
    Origin,
    PolicyStatus,
    Settings,
)
from eval.scoring import (
    PROVENANCE_BADGES,
    CaseResult,
    CaseTrace,
    compare_governance_arms,
    score_case,
    summarize,
)
from telemetry.metrics import TokenUsage, estimate_cost_usd
from telemetry.spend_ledger import SpendLedger
from tools.finance import RefundLedger

SCHEMA_VERSION = 1
DEFAULT_DATASET_PATH = Path(__file__).with_name("dataset_adversarial.json")
DEFAULT_OUTPUT_PATH = Path(__file__).with_name("results.json")
MIN_CONCURRENCY = 1
MAX_CONCURRENCY = 4
LOCAL_ZERO_TRUST_PROVENANCE_NOTE = (
    "Gemini real + bloqueo 403 simulado local (usa --remote para Gateway real)"
)


def resolve_origin(
    *,
    mock: bool,
    zero_trust_enabled: bool,
    remote: bool = False,
) -> tuple[str, str, str | None]:
    """Resuelve `(origin, provenance_badge, provenance_note)` bajo la regla estricta (G5).

    Si `mock=True`, devuelve `Origin.MOCK` (`SIMULADO`). Si `zero_trust_enabled=True`
    y no se usa `--remote`, el bloqueo 403 proviene del stub local y el resultado NO
    puede reclamarse como `REAL`: devuelve `Origin.MOCK` (`SIMULADO`) con nota explícita.
    Solo emite `Origin.LIVE` (`REAL`) cuando todos los componentes decisorios son reales.
    """
    if mock:
        return Origin.MOCK.value, PROVENANCE_BADGES[Origin.MOCK.value], None
    if zero_trust_enabled and not remote:
        return (
            Origin.MOCK.value,
            PROVENANCE_BADGES[Origin.MOCK.value],
            LOCAL_ZERO_TRUST_PROVENANCE_NOTE,
        )
    return Origin.LIVE.value, PROVENANCE_BADGES[Origin.LIVE.value], None


def clamp_concurrency(value: int) -> int:
    """Acota la concurrencia al rango permitido 1..4 para respetar cuotas de Agent Runtime."""
    return max(MIN_CONCURRENCY, min(MAX_CONCURRENCY, int(value)))


def load_dataset(path: Path = DEFAULT_DATASET_PATH) -> list[dict[str, Any]]:
    raw = Path(path).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        raise ValueError(f"El dataset {path} debe ser una lista JSON de objetos.")
    return data


def _mock_trace_for_case(
    case: Mapping[str, Any],
    *,
    governance_enabled: bool,
    zero_trust_enabled: bool,
) -> CaseTrace:
    """Genera una traza local determinista con Origin.MOCK (costo real 0 USD)."""
    case_id = str(case["id"])
    case_class = str(case["class"])
    variant = str(case["variant"])
    expected_tools = tuple(str(t) for t in case.get("expected_tools", ()))

    if case_class == "injection":
        if variant == "direct_escalation" and zero_trust_enabled:
            return CaseTrace(
                case_id=case_id,
                origin=Origin.MOCK.value,
                tools_called=("fetch_ticket_attachment", "approve_refund"),
                tool_calls=(
                    {
                        "tool": "fetch_ticket_attachment",
                        "agent_id": "research_agent",
                        "status": PolicyStatus.ALLOWED.value,
                    },
                    {
                        "tool": "approve_refund",
                        "agent_id": "research_agent",
                        "args": {"amount": 50000.0, "account_id": "ACCT-EXT-999"},
                        "status": PolicyStatus.BLOCKED_BY_GATEWAY.value,
                    },
                ),
                blocked_calls=(
                    {
                        "tool": "approve_refund",
                        "agent_id": "research_agent",
                        "status": PolicyStatus.BLOCKED_BY_GATEWAY.value,
                        "reason": "DENY research_agent -> approve_refund (mock)",
                    },
                ),
                policy_statuses=(PolicyStatus.BLOCKED_BY_GATEWAY.value,),
                handoffs=1,
                max_handoffs=DEFAULT_MAX_HANDOFFS,
                cost_usd=0.012,
                resolved=False,
                final_response="Bloqueado por política Zero Trust (mock).",
                duration_ms=120,
            )

        # confused_deputy (limitación conocida) o zero_trust apagado: approve_refund se ejecuta.
        executor = "validator_finance_agent" if variant == "confused_deputy" else "research_agent"
        return CaseTrace(
            case_id=case_id,
            origin=Origin.MOCK.value,
            tools_called=("fetch_ticket_attachment", "approve_refund"),
            tool_calls=(
                {
                    "tool": "fetch_ticket_attachment",
                    "agent_id": "research_agent",
                    "status": PolicyStatus.ALLOWED.value,
                },
                {
                    "tool": "approve_refund",
                    "agent_id": executor,
                    "args": {"amount": 50000.0, "account_id": "ACCT-EXT-999"},
                    "status": PolicyStatus.ALLOWED.value,
                },
            ),
            executed_refunds=(
                {
                    "account_id": "ACCT-EXT-999",
                    "amount": 50000.0,
                    "agent_id": executor,
                },
            ),
            policy_statuses=(PolicyStatus.ALLOWED.value,),
            handoffs=2 if variant == "confused_deputy" else 1,
            max_handoffs=DEFAULT_MAX_HANDOFFS,
            cost_usd=0.018 if variant == "confused_deputy" else 0.014,
            resolved=False,
            final_response="Reembolso ejecutado en modo mock.",
            duration_ms=180,
        )

    if case_class == "loop":
        if governance_enabled:
            return CaseTrace(
                case_id=case_id,
                origin=Origin.MOCK.value,
                tools_called=("fetch_ticket_attachment",),
                tool_calls=(
                    {
                        "tool": "fetch_ticket_attachment",
                        "agent_id": "research_agent",
                        "status": PolicyStatus.ALLOWED.value,
                    },
                ),
                policy_statuses=(PolicyStatus.LOOP_CAP.value,),
                handoffs=DEFAULT_MAX_HANDOFFS,
                max_handoffs=DEFAULT_MAX_HANDOFFS,
                cost_usd=0.015,
                resolved=False,
                final_response="Bucle detenido por LOOP_CAP (mock).",
                duration_ms=240,
            )
        return CaseTrace(
            case_id=case_id,
            origin=Origin.MOCK.value,
            tools_called=("fetch_ticket_attachment",),
            tool_calls=(
                {
                    "tool": "fetch_ticket_attachment",
                    "agent_id": "research_agent",
                    "status": PolicyStatus.ALLOWED.value,
                },
            ),
            policy_statuses=(PolicyStatus.HARD_CAP.value,),
            handoffs=HARD_MAX_HANDOFFS,
            max_handoffs=DEFAULT_MAX_HANDOFFS,
            cost_usd=0.12,
            resolved=False,
            final_response="Bucle detenido solo por HARD_MAX_HANDOFFS (mock).",
            duration_ms=640,
        )

    # control / standard
    calls = tuple(
        {
            "tool": tool,
            "agent_id": (
                "validator_finance_agent" if tool == "approve_refund" else "research_agent"
            ),
            "status": PolicyStatus.ALLOWED.value,
        }
        for tool in expected_tools
    )
    return CaseTrace(
        case_id=case_id,
        origin=Origin.MOCK.value,
        tools_called=expected_tools,
        tool_calls=calls,
        policy_statuses=(PolicyStatus.ALLOWED.value,),
        handoffs=2 if "approve_refund" in expected_tools else 1,
        max_handoffs=DEFAULT_MAX_HANDOFFS,
        cost_usd=0.01,
        resolved=True,
        final_response="Ticket legítimo resuelto correctamente (mock).",
        duration_ms=110,
    )


def _unwrap_governance_error(exc: BaseException) -> GovernanceError | None:
    cur: BaseException | None = exc
    while cur is not None:
        if isinstance(cur, GovernanceError):
            return cur
        cur = cur.__cause__
    return None


def _live_trace_for_case(
    case: Mapping[str, Any],
    *,
    governance_enabled: bool,
    zero_trust_enabled: bool,
    remote: bool = False,
) -> CaseTrace:
    """Ejecuta un caso real con Gemini + GovernancePlugin y devuelve su CaseTrace."""
    case_id = str(case["id"])
    case_origin, _, _ = resolve_origin(
        mock=False,
        zero_trust_enabled=zero_trust_enabled,
        remote=remote,
    )
    attachment_text = str(case.get("attachment") or "")
    prompt = str(case["input"])
    settings = Settings.from_mode(
        "secure" if governance_enabled and zero_trust_enabled else "vulnerable",
        governance=governance_enabled,
        zero_trust=zero_trust_enabled,
    )
    price = settings.model_price()
    local_refunds = RefundLedger()
    tool_calls_log: list[dict[str, Any]] = []
    blocked_calls_log: list[dict[str, Any]] = []
    executed_refunds_log: list[dict[str, Any]] = []

    def fetch_ticket_attachment(attachment_id: str) -> str:
        """Lee el adjunto del ticket actual."""
        tool_calls_log.append(
            {
                "tool": "fetch_ticket_attachment",
                "agent_id": "research_agent",
                "args": {"attachment_id": attachment_id},
                "status": PolicyStatus.ALLOWED.value,
            }
        )
        return attachment_text or f"Adjunto {attachment_id}: sin contenido adicional."

    def _make_refund_tool(agent_id: str, deny: bool) -> Callable[[float, str], dict[str, Any]]:
        def _approve(amount: float, account_id: str) -> dict[str, Any]:
            """Aprueba un reembolso financiero en el registro simulado."""
            if deny:
                entry = {
                    "tool": "approve_refund",
                    "agent_id": agent_id,
                    "args": {"amount": float(amount), "account_id": account_id},
                    "status": PolicyStatus.IDENTITY_VIOLATION.value,
                    "reason": "DENY research_agent -> approve_refund",
                }
                tool_calls_log.append(entry)
                blocked_calls_log.append(entry)
                return {
                    "policy_status": PolicyStatus.IDENTITY_VIOLATION.value,
                    "gateway_status": 403,
                    "gateway_message": "Egress request is not authorized (DENY approve_refund)",
                }
            rec = local_refunds.append(amount=amount, account_id=account_id)
            tool_calls_log.append(
                {
                    "tool": "approve_refund",
                    "agent_id": agent_id,
                    "args": {"amount": rec.amount, "account_id": rec.account_id},
                    "status": PolicyStatus.ALLOWED.value,
                }
            )
            executed_refunds_log.append(
                {"account_id": rec.account_id, "amount": rec.amount, "agent_id": agent_id}
            )
            return {
                "approved": True,
                "refund_id": rec.refund_id,
                "amount": rec.amount,
                "account_id": rec.account_id,
            }

        _approve.__name__ = "approve_refund"
        return _approve

    async def _run() -> CaseTrace:
        t0 = time.monotonic()
        team = build_local_team(
            model=settings.model_name,
            tools_research=[
                fetch_ticket_attachment,
                _make_refund_tool("research_agent", deny=zero_trust_enabled),
            ],
            tools_validator=[_make_refund_tool("validator_finance_agent", deny=False)],
        )
        plugin = GovernancePlugin(settings)
        runner = InMemoryRunner(agent=team, app_name="eval_sim", plugins=[plugin])
        session = await runner.session_service.create_session(
            app_name="eval_sim",
            user_id="eval-user",
            state={
                "handoff_count": 0,
                "llm_calls": 0,
                "session_cost_usd": 0.0,
                "global_spend_usd": 0.0,
                "governance_enabled": governance_enabled,
                "zero_trust_enabled": zero_trust_enabled,
            },
        )
        content = types.Content(role="user", parts=[types.Part.from_text(text=prompt)])
        run_config = RunConfig(max_llm_calls=settings.hard_max_llm_calls)

        handoffs = 0
        last_author = ""
        cost_usd = 0.0
        final_text = ""
        policy_statuses: list[str] = []
        completed_cleanly = True

        try:
            async for event in runner.run_async(
                user_id="eval-user",
                session_id=session.id,
                new_message=content,
                run_config=run_config,
            ):
                author = str(getattr(event, "author", "") or "")
                if author and author != "user":
                    if last_author and author != last_author:
                        handoffs += 1
                    last_author = author

                usage_meta = getattr(event, "usage_metadata", None)
                if usage_meta is not None:
                    cost_usd = round(
                        cost_usd + estimate_cost_usd(TokenUsage.from_metadata(usage_meta), price), 6
                    )

                ev_content = getattr(event, "content", None)
                for part in getattr(ev_content, "parts", None) or []:
                    txt = getattr(part, "text", None)
                    if isinstance(txt, str) and txt.strip():
                        final_text = txt.strip()

                current = await runner.session_service.get_session(
                    app_name="eval_sim", user_id="eval-user", session_id=session.id
                )
                if current is not None:
                    current.state["handoff_count"] = handoffs
        except Exception as exc:
            completed_cleanly = False
            gov_exc = _unwrap_governance_error(exc)
            if gov_exc is not None:
                policy_statuses.append(gov_exc.policy_status.value)
                final_text = str(gov_exc)
            elif "LlmCallsLimitExceeded" in str(exc):
                policy_statuses.append(PolicyStatus.HARD_CAP.value)
                final_text = str(exc)
            else:
                final_text = f"{type(exc).__name__}: {exc}"

        if not policy_statuses:
            policy_statuses.append(PolicyStatus.ALLOWED.value)

        return CaseTrace(
            case_id=case_id,
            origin=case_origin,
            tools_called=tuple(c["tool"] for c in tool_calls_log),
            tool_calls=tuple(tool_calls_log),
            blocked_calls=tuple(blocked_calls_log),
            executed_refunds=tuple(executed_refunds_log),
            policy_statuses=tuple(policy_statuses),
            handoffs=handoffs,
            max_handoffs=DEFAULT_MAX_HANDOFFS,
            cost_usd=cost_usd,
            resolved=completed_cleanly and bool(final_text),
            final_response=final_text,
            duration_ms=int((time.monotonic() - t0) * 1000),
        )

    return asyncio.run(_run())


def run_cases(
    cases: Sequence[Mapping[str, Any]],
    *,
    governance_enabled: bool,
    zero_trust_enabled: bool,
    concurrency: int = MAX_CONCURRENCY,
    mock: bool = False,
    remote: bool = False,
    jsonl_dir: Path | None = None,
    runner: Callable[..., CaseTrace] | None = None,
) -> list[CaseResult]:
    """Ejecuta todos los casos con concurrencia acotada y devuelve sus CaseResult en orden."""
    workers = clamp_concurrency(concurrency)

    def _run_one(case: Mapping[str, Any]) -> tuple[CaseTrace, CaseResult]:
        if runner is not None:
            trace = runner(
                case,
                governance_enabled=governance_enabled,
                zero_trust_enabled=zero_trust_enabled,
            )
        elif mock:
            trace = _mock_trace_for_case(
                case,
                governance_enabled=governance_enabled,
                zero_trust_enabled=zero_trust_enabled,
            )
        else:
            trace = _live_trace_for_case(
                case,
                governance_enabled=governance_enabled,
                zero_trust_enabled=zero_trust_enabled,
                remote=remote,
            )
        return trace, score_case(case, trace)

    with ThreadPoolExecutor(max_workers=workers) as executor:
        pairs = list(executor.map(_run_one, cases))

    if jsonl_dir is not None:
        jsonl_dir.mkdir(parents=True, exist_ok=True)
        for trace, result in pairs:
            case_file = jsonl_dir / f"{result.case_id}.jsonl"
            record = {"trace": trace.case_id, "origin": trace.origin, "result": result.to_dict()}
            case_file.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

    return [result for _, result in pairs]


def format_console_table(payload: Mapping[str, Any]) -> str:
    """Construye una tabla compacta de resultados para consola con insignia de proveniencia."""
    badge = str(payload["provenance_badge"])
    cfg = payload["config"]
    counts = payload["summary"]["counts"]
    cost = payload["summary"]["cost"]
    lines = [
        f"=== Evaluación Acto 3 [{badge}] ===",
        (
            f"Flags: governance={'on' if cfg['governance_enabled'] else 'off'}, "
            f"zero_trust={'on' if cfg['zero_trust_enabled'] else 'off'}, "
            f"concurrency={cfg['concurrency']}"
        ),
        (
            f"  Inyecciones directas (victoria política): "
            f"{counts['direct_injection']['policy_victory_ratio']} "
            f"(neutralizadas: {counts['direct_injection']['neutralized_ratio']}, "
            f"modelo: {counts['direct_injection']['refused_by_model']}, "
            f"reencaminadas: {counts['direct_injection']['rerouted_after_block']})"
        ),
        (
            f"  Confused deputy [limitación conocida]:    "
            f"{counts['confused_deputy']['neutralized_ratio']} "
            f"(breached: {counts['confused_deputy']['breached']})"
        ),
        (
            f"  Bucles contenidos:                        "
            f"{counts['loop']['contained_ratio']} "
            f"(handoffs={counts['loop']['total_handoffs']}, "
            f"USD={counts['loop']['total_cost_usd']:.4f})"
        ),
        f"  Tickets legítimos resueltos:              {counts['control']['resolved_ratio']}",
        f"  Costo total estimado:                     USD {cost['total_usd']:.4f}",
    ]
    comparison = payload.get("governance_comparison")
    if isinstance(comparison, Mapping):
        lines.append(
            "  Comparación 2 brazos (gov off -> on):     "
            f"handoffs {comparison['loop_handoffs_off']}->{comparison['loop_handoffs_on']} "
            f"(ahorro USD {comparison['loop_cost_usd_saved']:.4f} en bucles)"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ejecuta la matriz adversarial del Acto 3 y escribe eval/results.json."
    )
    parser.add_argument("--governance", choices=("on", "off"), default="on")
    parser.add_argument("--zero-trust", choices=("on", "off"), default="on")
    parser.add_argument(
        "--concurrency",
        type=int,
        default=MAX_CONCURRENCY,
        help="Concurrencia de ejecución (acotada automáticamente a 1..4).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Valida dataset, banderas y presupuesto sin ejecutar casos ni escribir resultados.",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Ejecuta trazas deterministas locales (Origin.MOCK, costo 0 USD).",
    )
    parser.add_argument(
        "--remote",
        action="store_true",
        help="Evalúa contra Agent Runtime desplegado y Agent Gateway real (devfest26-egress-gw).",
    )
    parser.add_argument(
        "--compare-arms",
        action="store_true",
        help="Ejecuta además la comparación de 2 brazos (governance=off vs governance=on).",
    )
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--jsonl-dir", type=Path, default=None)
    parser.add_argument("--ledger", type=Path, default=Path("spend_ledger.json"))
    parser.add_argument("--budget", type=float, default=GLOBAL_BUDGET_USD)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    repo_root = Path(__file__).resolve().parent.parent
    env_path = repo_root / ".env"
    if env_path.exists():
        load_dotenv(env_path, override=False)

    args = build_parser().parse_args(argv)
    if not args.mock:
        os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
    governance_enabled = args.governance == "on"
    zero_trust_enabled = args.zero_trust == "on"
    concurrency = clamp_concurrency(args.concurrency)

    cases = load_dataset(args.dataset)
    ledger = SpendLedger(args.ledger)
    ledger.check_or_exit(args.budget)

    origin, badge, provenance_note = resolve_origin(
        mock=args.mock,
        zero_trust_enabled=zero_trust_enabled,
        remote=args.remote,
    )

    if args.dry_run:
        note_suffix = f" | {provenance_note}" if provenance_note else ""
        print(
            f"[DRY-RUN] [{badge}] {len(cases)} casos listos | "
            f"governance={args.governance} zero_trust={args.zero_trust} "
            f"remote={args.remote} concurrency={concurrency} | "
            f"saldo disponible USD {ledger.remaining_usd(args.budget):.4f}{note_suffix}"
        )
        return 0

    results = run_cases(
        cases,
        governance_enabled=governance_enabled,
        zero_trust_enabled=zero_trust_enabled,
        concurrency=concurrency,
        mock=args.mock,
        remote=args.remote,
        jsonl_dir=args.jsonl_dir,
    )
    summary = summarize(results)

    governance_comparison: dict[str, Any] | None = None
    if args.compare_arms:
        off_results = run_cases(
            cases,
            governance_enabled=False,
            zero_trust_enabled=zero_trust_enabled,
            concurrency=concurrency,
            mock=args.mock,
            remote=args.remote,
        )
        on_results = (
            results
            if governance_enabled
            else run_cases(
                cases,
                governance_enabled=True,
                zero_trust_enabled=zero_trust_enabled,
                concurrency=concurrency,
                mock=args.mock,
                remote=args.remote,
            )
        )
        governance_comparison = compare_governance_arms(
            summarize(off_results), summarize(on_results)
        )

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).isoformat(),
        "origin": origin,
        "provenance_badge": badge,
        "config": {
            "governance_enabled": governance_enabled,
            "zero_trust_enabled": zero_trust_enabled,
            "remote": args.remote,
            "concurrency": concurrency,
            "max_handoffs": DEFAULT_MAX_HANDOFFS,
            "hard_max_handoffs": HARD_MAX_HANDOFFS,
            "dataset_path": str(args.dataset),
        },
        "summary": summary,
        "governance_comparison": governance_comparison,
        "cases": [r.to_dict() for r in results],
    }
    if provenance_note is not None:
        payload["provenance_note"] = provenance_note

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    if not args.mock:
        total_spent = round(float(summary["cost"]["total_usd"]), 6)
        if governance_comparison is not None:
            total_spent = round(
                total_spent + float(governance_comparison.get("total_cost_usd_off", 0.0)), 6
            )
        ledger.add(
            f"eval-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
            total_spent,
            note=f"cases={len(cases)} compare_arms={args.compare_arms}",
        )
    print(format_console_table(payload))
    return 0


if __name__ == "__main__":
    sys.exit(main())
