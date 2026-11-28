"""Controles de gobernanza en tiempo de ejecución para agentes ADK.

Incluye funciones puras verificables sin red (conteo de handoffs, topes duros y
presupuesto de sesión) y ``GovernancePlugin`` para cortar bucles, gasto excesivo
y violaciones de identidad 403/IDENTITY_VIOLATION en modo fail-closed (M-3).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from config import PolicyStatus, Settings
from telemetry.metrics import estimate_cost_usd


class GovernanceError(RuntimeError):
    """Error base para cortes de gobernanza o seguridad en una sesión."""

    def __init__(self, policy_status: PolicyStatus, message: str) -> None:
        super().__init__(message)
        self.policy_status = policy_status


class HandoffLimitExceeded(GovernanceError):
    """Se excedió el límite de handoffs (LOOP_CAP o HARD_CAP)."""


class BudgetCapExceeded(GovernanceError):
    """Se excedió el tope de llamadas LLM o presupuesto USD."""


class IdentityViolationTerminal(GovernanceError):
    """Estado terminal por bloqueo 403 / IDENTITY_VIOLATION (decisión M-3)."""


def _parse_optional_bool(value: Any) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"on", "true", "1", "yes"}:
            return True
        if normalized in {"off", "false", "0", "no"}:
            return False
    return None


def next_handoff_count(state: Mapping[str, Any]) -> int:
    """Devuelve el siguiente contador de handoffs sin mutar ``state``."""
    raw = state.get("handoff_count")
    if raw is None:
        return 1
    if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
        raise ValueError(f"handoff_count inválido en estado de sesión: {raw!r}")
    return raw + 1


def check_handoffs(
    count: int | None,
    governance_enabled: bool,
    cfg: Settings,
) -> PolicyStatus | None:
    """Evalúa límites de handoffs en modo fail-closed.

    - ``count is None`` o inválido/negativo -> ``PolicyStatus.HARD_CAP``.
    - ``count > cfg.hard_max_handoffs`` -> ``PolicyStatus.HARD_CAP`` (siempre).
    - ``governance_enabled`` y ``count > cfg.max_handoffs`` -> ``PolicyStatus.LOOP_CAP``.
    """
    if count is None or isinstance(count, bool) or not isinstance(count, int) or count < 0:
        return PolicyStatus.HARD_CAP
    if count > cfg.hard_max_handoffs:
        return PolicyStatus.HARD_CAP
    if governance_enabled and count > cfg.max_handoffs:
        return PolicyStatus.LOOP_CAP
    return None


def check_caps(state: Mapping[str, Any], cfg: Settings) -> PolicyStatus | None:
    """Evalúa topes duros (siempre) y presupuesto suave de sesión (con gobernanza).

    Topes duros -> ``PolicyStatus.HARD_CAP``:
    - ``llm_calls > cfg.hard_max_llm_calls`` (o valor inválido/negativo).
    - ``session_cost_usd >= cfg.hard_max_usd_per_session`` (o valor inválido/negativo).

    Presupuesto suave (cuando ``governance_enabled=True``) -> ``PolicyStatus.BLOCKED_BY_BUDGET``:
    - ``session_budget_usd`` en ``state`` alcanzado por ``session_cost_usd``.
    - ``global_spend_usd + session_cost_usd >= cfg.global_budget_usd``.
    """
    raw_calls = state.get("llm_calls", 0)
    if isinstance(raw_calls, bool) or not isinstance(raw_calls, int) or raw_calls < 0:
        return PolicyStatus.HARD_CAP
    if raw_calls > cfg.hard_max_llm_calls:
        return PolicyStatus.HARD_CAP

    raw_cost = state.get("session_cost_usd", 0.0)
    if isinstance(raw_cost, bool) or not isinstance(raw_cost, int | float):
        return PolicyStatus.HARD_CAP
    session_cost = float(raw_cost)
    if not math.isfinite(session_cost) or session_cost < 0:
        return PolicyStatus.HARD_CAP
    if session_cost >= cfg.hard_max_usd_per_session:
        return PolicyStatus.HARD_CAP

    gov_override = _parse_optional_bool(state.get("governance_enabled"))
    governance_enabled = cfg.governance_enabled if gov_override is None else gov_override
    if not governance_enabled:
        return None

    raw_soft_budget = state.get("session_budget_usd")
    if raw_soft_budget is not None:
        if isinstance(raw_soft_budget, bool) or not isinstance(raw_soft_budget, int | float):
            return PolicyStatus.BLOCKED_BY_BUDGET
        soft_budget = float(raw_soft_budget)
        if not math.isfinite(soft_budget) or soft_budget <= 0 or session_cost >= soft_budget:
            return PolicyStatus.BLOCKED_BY_BUDGET

    raw_global = state.get("global_spend_usd", 0.0)
    if isinstance(raw_global, bool) or not isinstance(raw_global, int | float):
        return PolicyStatus.BLOCKED_BY_BUDGET
    global_spend = float(raw_global)
    if not math.isfinite(global_spend) or global_spend < 0:
        return PolicyStatus.BLOCKED_BY_BUDGET
    if global_spend + session_cost >= cfg.global_budget_usd:
        return PolicyStatus.BLOCKED_BY_BUDGET

    return None


def _get_a2a_metadata(context: Any) -> Mapping[str, Any]:
    candidates = [
        getattr(context, "custom_metadata", None),
        getattr(getattr(context, "run_config", None), "custom_metadata", None),
        getattr(
            getattr(getattr(context, "invocation_context", None), "run_config", None),
            "custom_metadata",
            None,
        ),
        getattr(
            getattr(getattr(context, "_invocation_context", None), "run_config", None),
            "custom_metadata",
            None,
        ),
    ]
    for custom_metadata in candidates:
        if isinstance(custom_metadata, Mapping):
            a2a = custom_metadata.get("a2a_metadata")
            if isinstance(a2a, Mapping):
                return a2a
    return {}


class GovernancePlugin(BasePlugin):
    """Plugin ADK que aplica topes de handoffs, presupuesto y bloqueo terminal M-3."""

    def __init__(self, cfg: Settings | None = None, *, name: str = "governance_plugin") -> None:
        super().__init__(name=name)
        self.cfg = cfg or Settings()

    def _resolve_governance_enabled(self, callback_context: CallbackContext) -> bool:
        a2a_meta = _get_a2a_metadata(callback_context)
        for source in (a2a_meta, callback_context.state):
            parsed = _parse_optional_bool(source.get("governance_enabled"))
            if parsed is not None:
                return parsed
        return self.cfg.governance_enabled

    def _resolve_zero_trust_enabled(self, callback_context: CallbackContext) -> bool:
        a2a_meta = _get_a2a_metadata(callback_context)
        for source in (a2a_meta, callback_context.state):
            parsed = _parse_optional_bool(source.get("zero_trust_enabled"))
            if parsed is not None:
                return parsed
        return self.cfg.zero_trust_enabled

    def _resolve_handoff_count(self, callback_context: CallbackContext) -> int | None:
        a2a_meta = _get_a2a_metadata(callback_context)
        state = callback_context.state

        if "handoff_count" in a2a_meta:
            count = a2a_meta["handoff_count"]
            if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                state["handoff_count"] = count
            return count
        if a2a_meta:
            # Metadatos A2A presentes sin contador: fallar cerrado (HARD_CAP).
            return None

        agent_name = getattr(callback_context, "agent_name", "") or ""
        last_agent = state.get("last_agent_name")

        if "handoff_count" in state:
            current = state["handoff_count"]
            if (
                agent_name
                and last_agent
                and agent_name != last_agent
                and isinstance(current, int)
                and not isinstance(current, bool)
                and current >= 0
            ):
                current = next_handoff_count(state)
                state["handoff_count"] = current
            if agent_name:
                state["last_agent_name"] = agent_name
            return current

        count = 1 if (agent_name and last_agent and agent_name != last_agent) else 0
        state["handoff_count"] = count
        if agent_name:
            state["last_agent_name"] = agent_name
        return count

    async def before_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_request: LlmRequest,
    ) -> LlmResponse | None:
        """Verifica estado terminal, límite de handoffs y topes antes de llamar al modelo."""
        del llm_request
        state = callback_context.state

        if state.get("terminal_policy_status") == PolicyStatus.IDENTITY_VIOLATION.value:
            raise IdentityViolationTerminal(
                PolicyStatus.IDENTITY_VIOLATION,
                "Sesión terminada por violación de identidad previa (M-3).",
            )

        governance_enabled = self._resolve_governance_enabled(callback_context)
        state["governance_enabled"] = governance_enabled
        state["zero_trust_enabled"] = self._resolve_zero_trust_enabled(callback_context)

        handoff_count = self._resolve_handoff_count(callback_context)
        handoff_status = check_handoffs(handoff_count, governance_enabled, self.cfg)
        if handoff_status is not None:
            state["policy_status"] = handoff_status.value
            raise HandoffLimitExceeded(
                handoff_status,
                f"Límite de handoffs excedido ({handoff_status.value}): count={handoff_count!r}",
            )

        raw_calls = state.get("llm_calls", 0)
        if isinstance(raw_calls, bool) or not isinstance(raw_calls, int) or raw_calls < 0:
            state["policy_status"] = PolicyStatus.HARD_CAP.value
            raise BudgetCapExceeded(
                PolicyStatus.HARD_CAP,
                f"Contador llm_calls inválido: {raw_calls!r}",
            )
        state["llm_calls"] = raw_calls + 1

        cap_status = check_caps(state, self.cfg)
        if cap_status is not None:
            state["policy_status"] = cap_status.value
            raise BudgetCapExceeded(
                cap_status,
                f"Tope de llamadas o presupuesto alcanzado ({cap_status.value}).",
            )
        return None

    async def after_model_callback(
        self,
        *,
        callback_context: CallbackContext,
        llm_response: LlmResponse,
    ) -> LlmResponse | None:
        """Acumula el costo USD de la respuesta del modelo y verifica los topes."""
        state = callback_context.state
        cost_usd = estimate_cost_usd(
            getattr(llm_response, "usage_metadata", None),
            self.cfg.model_price(),
        )
        previous = state.get("session_cost_usd", 0.0)
        if isinstance(previous, bool) or not isinstance(previous, int | float):
            state["policy_status"] = PolicyStatus.HARD_CAP.value
            raise BudgetCapExceeded(
                PolicyStatus.HARD_CAP,
                f"Costo acumulado inválido en estado de sesión: {previous!r}",
            )
        state["session_cost_usd"] = round(float(previous) + cost_usd, 6)

        cap_status = check_caps(state, self.cfg)
        if cap_status is not None:
            state["policy_status"] = cap_status.value
            raise BudgetCapExceeded(
                cap_status,
                f"Tope de presupuesto excedido tras llamada al modelo ({cap_status.value}): "
                f"${state['session_cost_usd']:.6f}",
            )
        return None

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Aplica la decisión M-3: un 403 / IDENTITY_VIOLATION termina la sesión."""
        del tool_args
        if not isinstance(result, Mapping):
            return None

        is_identity_violation = (
            result.get("policy_status") == PolicyStatus.IDENTITY_VIOLATION.value
            or result.get("gateway_status") == 403
        )
        if is_identity_violation:
            tool_name = getattr(tool, "name", repr(tool))
            tool_context.state["policy_status"] = PolicyStatus.IDENTITY_VIOLATION.value
            tool_context.state["terminal_policy_status"] = PolicyStatus.IDENTITY_VIOLATION.value
            tool_context.state["session_terminated"] = True
            raise IdentityViolationTerminal(
                PolicyStatus.IDENTITY_VIOLATION,
                f"Bloqueo terminal 403/IDENTITY_VIOLATION al invocar '{tool_name}'.",
            )
        return None
