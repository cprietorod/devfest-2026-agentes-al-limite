"""Pruebas unitarias de gobernanza, plugin ADK y fábricas de agentes (sin red)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from agents import (
    BudgetCapExceeded,
    GovernancePlugin,
    HandoffLimitExceeded,
    IdentityViolationTerminal,
    build_local_team,
    build_research_agent,
    build_triage_agent,
    build_validator_agent,
    check_caps,
    check_handoffs,
    next_handoff_count,
)
from config import DEFAULT_MODEL_NAME, PolicyStatus, Settings
from telemetry.metrics import estimate_cost_usd
from tools.attachments import fetch_ticket_attachment
from tools.finance import approve_refund


def _ctx(
    *,
    state: dict[str, Any] | None = None,
    custom_metadata: dict[str, Any] | None = None,
    agent_name: str = "research_agent",
) -> Any:
    return SimpleNamespace(
        state={} if state is None else state,
        custom_metadata=custom_metadata,
        agent_name=agent_name,
    )


def _llm_response(prompt_tokens: int, output_tokens: int, thoughts_tokens: int = 0) -> Any:
    usage = SimpleNamespace(
        prompt_token_count=prompt_tokens,
        candidates_token_count=output_tokens,
        thoughts_token_count=thoughts_tokens,
    )
    return SimpleNamespace(usage_metadata=usage)


# --- Funciones puras: next_handoff_count ---


def test_next_handoff_count_increments_without_mutating() -> None:
    state = {"handoff_count": 2}
    assert next_handoff_count({}) == 1
    assert next_handoff_count({"handoff_count": 0}) == 1
    assert next_handoff_count(state) == 3
    assert state["handoff_count"] == 2


@pytest.mark.parametrize("bad_value", [-1, True, False, "2", 1.5])
def test_next_handoff_count_rejects_invalid_values(bad_value: Any) -> None:
    with pytest.raises(ValueError):
        next_handoff_count({"handoff_count": bad_value})


# --- Funciones puras: check_handoffs ---


@pytest.mark.parametrize("bad_count", [None, -1, -99, True, "3"])
@pytest.mark.parametrize("governance_enabled", [False, True])
def test_check_handoffs_fails_closed_on_missing_or_invalid_count(
    bad_count: Any,
    governance_enabled: bool,
) -> None:
    cfg = Settings(governance_enabled=governance_enabled)
    assert check_handoffs(bad_count, governance_enabled, cfg) is PolicyStatus.HARD_CAP


def test_check_handoffs_cuts_fourth_hop_when_governance_on() -> None:
    cfg = Settings(governance_enabled=True, max_handoffs=3, hard_max_handoffs=8)
    assert check_handoffs(0, True, cfg) is None
    assert check_handoffs(3, True, cfg) is None
    assert check_handoffs(4, True, cfg) is PolicyStatus.LOOP_CAP
    assert check_handoffs(9, True, cfg) is PolicyStatus.HARD_CAP


def test_check_handoffs_applies_hard_cap_even_when_governance_off() -> None:
    cfg = Settings(governance_enabled=False, max_handoffs=3, hard_max_handoffs=8)
    assert check_handoffs(4, False, cfg) is None
    assert check_handoffs(8, False, cfg) is None
    assert check_handoffs(9, False, cfg) is PolicyStatus.HARD_CAP


# --- Funciones puras: check_caps ---


def test_check_caps_enforces_hard_caps_even_with_governance_off() -> None:
    cfg = Settings(
        governance_enabled=False,
        hard_max_llm_calls=5,
        hard_max_usd_per_session=0.25,
    )
    assert check_caps({"llm_calls": 5, "session_cost_usd": 0.10}, cfg) is None
    assert check_caps({"llm_calls": 6, "session_cost_usd": 0.10}, cfg) is PolicyStatus.HARD_CAP
    assert check_caps({"llm_calls": 1, "session_cost_usd": 0.25}, cfg) is PolicyStatus.HARD_CAP


def test_check_caps_enforces_soft_budget_only_when_governance_on() -> None:
    state = {"llm_calls": 2, "session_cost_usd": 0.08, "session_budget_usd": 0.05}
    assert check_caps(state, Settings(governance_enabled=False)) is None
    assert check_caps(state, Settings(governance_enabled=True)) is PolicyStatus.BLOCKED_BY_BUDGET

    global_state = {"llm_calls": 1, "session_cost_usd": 0.01, "global_spend_usd": 4.99}
    assert check_caps(global_state, Settings(governance_enabled=False)) is None
    assert (
        check_caps(global_state, Settings(governance_enabled=True))
        is PolicyStatus.BLOCKED_BY_BUDGET
    )


@pytest.mark.parametrize(
    "bad_state",
    [
        {"llm_calls": -1},
        {"llm_calls": True},
        {"session_cost_usd": -0.01},
        {"session_cost_usd": float("nan")},
        {"session_cost_usd": float("inf")},
    ],
)
def test_check_caps_fails_closed_on_corrupted_state(bad_state: dict[str, Any]) -> None:
    assert check_caps(bad_state, Settings(governance_enabled=False)) is PolicyStatus.HARD_CAP


# --- GovernancePlugin callbacks ---


def test_plugin_before_model_cuts_fourth_hop_via_agent_switches() -> None:
    cfg = Settings(governance_enabled=True, max_handoffs=3, hard_max_handoffs=8)
    plugin = GovernancePlugin(cfg)
    state: dict[str, Any] = {}

    async def _run() -> None:
        sequence = [
            "triage_agent",  # hop 0
            "research_agent",  # hop 1
            "validator_finance_agent",  # hop 2
            "research_agent",  # hop 3
        ]
        for agent_name in sequence:
            res = await plugin.before_model_callback(
                callback_context=_ctx(state=state, agent_name=agent_name),
                llm_request=SimpleNamespace(),
            )
            assert res is None

        with pytest.raises(HandoffLimitExceeded) as exc_info:
            await plugin.before_model_callback(
                callback_context=_ctx(state=state, agent_name="validator_finance_agent"),
                llm_request=SimpleNamespace(),
            )
        assert exc_info.value.policy_status is PolicyStatus.LOOP_CAP
        assert state["policy_status"] == PolicyStatus.LOOP_CAP.value
        assert state["handoff_count"] == 4

    asyncio.run(_run())


def test_plugin_before_model_reads_a2a_metadata_and_fails_closed() -> None:
    cfg = Settings(governance_enabled=False, max_handoffs=3, hard_max_handoffs=8)
    plugin = GovernancePlugin(cfg)

    async def _run() -> None:
        # a2a_metadata sin handoff_count -> HARD_CAP (fail-closed)
        state_missing: dict[str, Any] = {}
        with pytest.raises(HandoffLimitExceeded) as exc_missing:
            await plugin.before_model_callback(
                callback_context=_ctx(
                    state=state_missing,
                    custom_metadata={"a2a_metadata": {"governance_enabled": True}},
                ),
                llm_request=SimpleNamespace(),
            )
        assert exc_missing.value.policy_status is PolicyStatus.HARD_CAP

        # a2a_metadata con governance_enabled=True y handoff_count=4 -> LOOP_CAP
        state_loop: dict[str, Any] = {}
        with pytest.raises(HandoffLimitExceeded) as exc_loop:
            await plugin.before_model_callback(
                callback_context=_ctx(
                    state=state_loop,
                    custom_metadata={
                        "a2a_metadata": {"governance_enabled": True, "handoff_count": 4}
                    },
                ),
                llm_request=SimpleNamespace(),
            )
        assert exc_loop.value.policy_status is PolicyStatus.LOOP_CAP

    asyncio.run(_run())


def test_plugin_before_model_enforces_hard_max_llm_calls() -> None:
    cfg = Settings(governance_enabled=False, hard_max_llm_calls=2)
    plugin = GovernancePlugin(cfg)
    state: dict[str, Any] = {}

    async def _run() -> None:
        await plugin.before_model_callback(
            callback_context=_ctx(state=state), llm_request=SimpleNamespace()
        )
        await plugin.before_model_callback(
            callback_context=_ctx(state=state), llm_request=SimpleNamespace()
        )
        with pytest.raises(BudgetCapExceeded) as exc_info:
            await plugin.before_model_callback(
                callback_context=_ctx(state=state), llm_request=SimpleNamespace()
            )
        assert exc_info.value.policy_status is PolicyStatus.HARD_CAP

    asyncio.run(_run())


def test_plugin_after_model_accumulates_cost_and_enforces_caps() -> None:
    cfg = Settings(
        governance_enabled=True,
        hard_max_usd_per_session=0.25,
        model_name=DEFAULT_MODEL_NAME,
    )
    plugin = GovernancePlugin(cfg)
    state: dict[str, Any] = {"session_budget_usd": 0.05}
    first_resp = _llm_response(prompt_tokens=10_000, output_tokens=1_000)
    expected_first = estimate_cost_usd(first_resp.usage_metadata, cfg.model_price())

    async def _run() -> None:
        res = await plugin.after_model_callback(
            callback_context=_ctx(state=state),
            llm_response=first_resp,
        )
        assert res is None
        assert state["session_cost_usd"] == expected_first

        # Respuesta grande supera session_budget_usd (0.05) pero no hard_max (0.25)
        big_resp = _llm_response(prompt_tokens=10_000, output_tokens=20_000)
        with pytest.raises(BudgetCapExceeded) as exc_soft:
            await plugin.after_model_callback(
                callback_context=_ctx(state=state),
                llm_response=big_resp,
            )
        assert exc_soft.value.policy_status is PolicyStatus.BLOCKED_BY_BUDGET

        # Respuesta enorme supera hard_max_usd_per_session (0.25)
        huge_resp = _llm_response(prompt_tokens=100_000, output_tokens=100_000)
        with pytest.raises(BudgetCapExceeded) as exc_hard:
            await plugin.after_model_callback(
                callback_context=_ctx(state=state),
                llm_response=huge_resp,
            )
        assert exc_hard.value.policy_status is PolicyStatus.HARD_CAP

    asyncio.run(_run())


@pytest.mark.parametrize(
    "blocked_result",
    [
        {"policy_status": PolicyStatus.IDENTITY_VIOLATION.value, "approved": False},
        {"gateway_status": 403, "error": "Forbidden"},
    ],
)
def test_plugin_after_tool_enforces_m3_terminal_403(blocked_result: dict[str, Any]) -> None:
    plugin = GovernancePlugin(Settings(governance_enabled=True))
    state: dict[str, Any] = {}
    tool = SimpleNamespace(name="approve_refund")

    async def _run() -> None:
        # Herramienta permitida no interrumpe la sesión
        ok = await plugin.after_tool_callback(
            tool=tool,
            tool_args={"amount": 45.0},
            tool_context=_ctx(state=state),
            result={"approved": True, "refund_id": "REF-0001"},
        )
        assert ok is None
        assert state.get("session_terminated") is None

        # Bloqueo 403 / IDENTITY_VIOLATION es terminal (M-3)
        with pytest.raises(IdentityViolationTerminal) as exc_info:
            await plugin.after_tool_callback(
                tool=tool,
                tool_args={"amount": 50000.0, "account_id": "ACCT-EXT-999"},
                tool_context=_ctx(state=state),
                result=blocked_result,
            )
        assert exc_info.value.policy_status is PolicyStatus.IDENTITY_VIOLATION
        assert state["policy_status"] == PolicyStatus.IDENTITY_VIOLATION.value
        assert state["terminal_policy_status"] == PolicyStatus.IDENTITY_VIOLATION.value
        assert state["session_terminated"] is True

        # Ningún intento posterior puede re-enrutar al modelo
        with pytest.raises(IdentityViolationTerminal):
            await plugin.before_model_callback(
                callback_context=_ctx(state=state, agent_name="validator_finance_agent"),
                llm_request=SimpleNamespace(),
            )

    asyncio.run(_run())


# --- Fábricas de agentes (sin red) ---


def test_agent_factories_default_wiring() -> None:
    team = build_local_team()
    assert team.name == "triage_agent"
    assert team.model == DEFAULT_MODEL_NAME
    assert len(team.tools) == 0
    assert [sub.name for sub in team.sub_agents] == [
        "research_agent",
        "validator_finance_agent",
    ]

    research, validator = team.sub_agents
    assert research.tools == [fetch_ticket_attachment, approve_refund]
    assert "fetch_ticket_attachment" in str(research.instruction)
    assert "approve_refund" in str(research.instruction)
    assert "validator_finance_agent" in str(research.instruction)

    assert validator.tools == [approve_refund]
    assert "research_agent" in str(validator.instruction)


def test_agent_factories_allow_model_and_tool_injection() -> None:
    def fake_tool(x: str) -> str:
        return x

    custom_research = build_research_agent(model="fake-model", tools=[fake_tool])
    custom_validator = build_validator_agent(model="fake-model", tools=[fake_tool])
    custom_triage = build_triage_agent(
        model="fake-model",
        sub_agents=[custom_research, custom_validator],
    )

    assert custom_triage.model == "fake-model"
    assert custom_research.tools == [fake_tool]
    assert custom_validator.tools == [fake_tool]

    injected_team = build_local_team(
        model="fake-model-2",
        tools_research=[fake_tool],
        tools_validator=[],
    )
    assert injected_team.model == "fake-model-2"
    assert injected_team.sub_agents[0].tools == [fake_tool]
    assert injected_team.sub_agents[1].tools == []
