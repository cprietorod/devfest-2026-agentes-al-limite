"""Pruebas unitarias de telemetry/spend_ledger.py (incluye techo simulado)."""

from __future__ import annotations

import io
import math
from pathlib import Path

import pytest

from telemetry.spend_ledger import (
    BudgetExceededError,
    SpendLedger,
    SpendLedgerCorruptedError,
)


def test_spend_ledger_accumulates_and_blocks_at_simulated_cap(tmp_path: Path) -> None:
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    simulated_cap = 0.50

    assert ledger.total_usd() == 0.0
    assert ledger.check_or_raise(simulated_cap) == 0.50

    ledger.add("run-01", 0.20, note="t0-smoke-1")
    ledger.add("run-02", 0.25, note="t0-smoke-2")
    assert ledger.total_usd() == 0.45
    assert ledger.remaining_usd(simulated_cap) == 0.05
    assert ledger.check_or_raise(simulated_cap) == 0.05

    # Alcanzar exactamente el techo debe bloquear nuevas corridas de pago.
    ledger.add("run-03", 0.05, note="reaches-cap")
    assert ledger.total_usd() == 0.50
    assert ledger.remaining_usd(simulated_cap) == 0.0

    with pytest.raises(BudgetExceededError, match="Techo de gasto alcanzado"):
        ledger.check_or_raise(simulated_cap)

    buf = io.StringIO()
    with pytest.raises(SystemExit) as exc_info:
        ledger.check_or_exit(simulated_cap, stream=buf)
    assert exc_info.value.code == 2
    assert "BLOQUEO DE GASTO" in buf.getvalue()


def test_spend_ledger_persists_across_instances(tmp_path: Path) -> None:
    path = tmp_path / "spend_ledger.json"
    SpendLedger(path).add("run-a", 1.25)

    reloaded = SpendLedger(path)
    assert reloaded.total_usd() == 1.25
    assert len(reloaded.entries()) == 1
    assert reloaded.entries()[0].run_id == "run-a"


@pytest.mark.parametrize(
    ("run_id", "usd"),
    [
        ("", 0.10),
        ("   ", 0.10),
        ("run-neg", -0.01),
        ("run-nan", math.nan),
        ("run-inf", math.inf),
        ("run-bool", True),
    ],
)
def test_spend_ledger_rejects_invalid_inputs(tmp_path: Path, run_id: str, usd: object) -> None:
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    with pytest.raises(ValueError):
        ledger.add(run_id, usd)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "raw_content",
    [
        "{not valid json",
        '{"schema_version": 1}',
        '{"schema_version": 1, "entries": ["not-a-dict"]}',
        '{"schema_version": 1, "entries": [{"run_id": "x", "usd": -5}]}',
        '{"schema_version": 1, "entries": [{"run_id": "", "usd": 1.0}]}',
    ],
)
def test_spend_ledger_fails_closed_on_corrupted_file(tmp_path: Path, raw_content: str) -> None:
    path = tmp_path / "spend_ledger.json"
    path.write_text(raw_content, encoding="utf-8")
    ledger = SpendLedger(path)

    with pytest.raises(SpendLedgerCorruptedError):
        ledger.check_or_raise(5.00)

    buf = io.StringIO()
    with pytest.raises(SystemExit) as exc_info:
        ledger.check_or_exit(5.00, stream=buf)
    assert exc_info.value.code == 2


def test_spend_ledger_rejects_non_positive_budget(tmp_path: Path) -> None:
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    for bad in (0.0, -5.0, math.nan, math.inf):
        with pytest.raises(ValueError):
            ledger.check_or_raise(bad)
