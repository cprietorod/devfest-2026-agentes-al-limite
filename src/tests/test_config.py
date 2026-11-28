"""Pruebas unitarias de config.py: modos, banderas, variables de entorno y límites."""

from __future__ import annotations

import argparse
import math

import pytest

from config import (
    GLOBAL_BUDGET_USD,
    HARD_MAX_HANDOFFS,
    HARD_MAX_LLM_CALLS,
    HARD_MAX_USD_PER_SESSION,
    Origin,
    PolicyStatus,
    Settings,
)


def test_from_mode_vulnerable_and_secure() -> None:
    vuln = Settings.from_mode("vulnerable", env={})
    assert vuln.governance_enabled is False
    assert vuln.zero_trust_enabled is False
    assert vuln.hard_max_handoffs == HARD_MAX_HANDOFFS
    assert vuln.hard_max_llm_calls == HARD_MAX_LLM_CALLS
    assert vuln.global_budget_usd == GLOBAL_BUDGET_USD

    secure = Settings.from_mode("secure", env={})
    assert secure.governance_enabled is True
    assert secure.zero_trust_enabled is True


def test_from_mode_allows_step_by_step_flag_overrides() -> None:
    act2a = Settings.from_mode("vulnerable", governance="on", zero_trust="off", env={})
    assert act2a.governance_enabled is True
    assert act2a.zero_trust_enabled is False

    act2b = Settings.from_mode("secure", governance="off", env={})
    assert act2b.governance_enabled is False
    assert act2b.zero_trust_enabled is True


def test_from_mode_reads_env_and_rejects_invalid_budget() -> None:
    cfg = Settings.from_mode(
        "secure",
        env={
            "GOOGLE_CLOUD_PROJECT": "mi-proyecto",
            "GOOGLE_CLOUD_LOCATION": "us-east1",
            "GLOBAL_BUDGET_USD": "2.50",
            "MODEL_NAME": "gemini-2.5-flash",
        },
    )
    assert cfg.project_id == "mi-proyecto"
    assert cfg.location == "us-east1"
    assert cfg.global_budget_usd == 2.50
    assert cfg.model_price().input_per_m > 0

    for bad_budget in ("0", "-1", "nan", "inf", "abc"):
        with pytest.raises(ValueError):
            Settings.from_mode("vulnerable", env={"GLOBAL_BUDGET_USD": bad_budget})


def test_from_mode_rejects_unknown_mode_and_bad_flags() -> None:
    with pytest.raises(ValueError, match="Modo desconocido"):
        Settings.from_mode("production", env={})

    with pytest.raises(ValueError, match="Bandera booleana"):
        Settings.from_mode("vulnerable", governance="maybe", env={})


def test_from_args_enforces_exactly_one_mode() -> None:
    args_ok = argparse.Namespace(
        vulnerable=False,
        secure=True,
        replay=None,
        governance=None,
        zero_trust="off",
        dashboard_url="http://127.0.0.1:9000",
    )
    cfg = Settings.from_args(args_ok, env={})
    assert cfg.governance_enabled is True
    assert cfg.zero_trust_enabled is False
    assert cfg.dashboard_url == "http://127.0.0.1:9000"

    args_conflict = argparse.Namespace(vulnerable=True, secure=True, replay=None)
    with pytest.raises(ValueError, match="exactamente un modo"):
        Settings.from_args(args_conflict, env={})

    args_none = argparse.Namespace(vulnerable=False, secure=False, replay=None)
    with pytest.raises(ValueError, match="exactamente un modo"):
        Settings.from_args(args_none, env={})


def test_settings_rejects_invalid_caps() -> None:
    with pytest.raises(ValueError, match="max_handoffs"):
        Settings(max_handoffs=0)

    with pytest.raises(ValueError, match="hard_max_handoffs"):
        Settings(max_handoffs=5, hard_max_handoffs=4)

    with pytest.raises(ValueError, match="hard_max_usd_per_session"):
        Settings(hard_max_usd_per_session=math.nan)

    with pytest.raises(ValueError, match="global_budget_usd"):
        Settings(global_budget_usd=0.0)


def test_worst_case_chain_usd_and_enums() -> None:
    cfg = Settings()
    assert cfg.worst_case_chain_usd == HARD_MAX_HANDOFFS * HARD_MAX_USD_PER_SESSION
    assert {o.value for o in Origin} == {"live", "recorded", "mock"}
    assert PolicyStatus.LOOP_CAP.value == "LOOP_CAP"
    assert PolicyStatus.IDENTITY_VIOLATION.value == "IDENTITY_VIOLATION"

    unknown_model = Settings(model_name="modelo-inexistente")
    with pytest.raises(KeyError):
        unknown_model.model_price()
