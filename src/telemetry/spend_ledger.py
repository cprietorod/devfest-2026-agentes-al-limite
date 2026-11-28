"""Registro persistente de gasto estimado en disco (fail-closed)."""

from __future__ import annotations

import json
import math
import os
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TextIO

SCHEMA_VERSION = 1


class BudgetExceededError(RuntimeError):
    """Se lanza cuando el gasto acumulado alcanza o supera el techo configurado."""


class SpendLedgerCorruptedError(RuntimeError):
    """Se lanza si spend_ledger.json está corrupto; falla cerrado por seguridad."""


@dataclass(frozen=True, slots=True)
class SpendEntry:
    run_id: str
    usd: float
    recorded_at: str
    note: str = ""


class SpendLedger:
    """Acumulador persistente de gasto en USD con escritura atómica."""

    def __init__(self, path: Path | str = Path("spend_ledger.json")) -> None:
        self.path = Path(path)

    def _read_entries(self) -> list[SpendEntry]:
        if not self.path.exists():
            return []

        try:
            raw = self.path.read_text(encoding="utf-8")
            payload: Any = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            raise SpendLedgerCorruptedError(
                f"No se pudo leer {self.path}: {exc}. "
                "Corrige o respalda el archivo antes de ejecutar llamadas de pago."
            ) from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
            raise SpendLedgerCorruptedError(
                f"Esquema inválido en {self.path}: falta la lista 'entries'."
            )

        entries: list[SpendEntry] = []
        for idx, item in enumerate(payload["entries"]):
            if not isinstance(item, dict):
                raise SpendLedgerCorruptedError(
                    f"Entrada #{idx} inválida en {self.path}: se esperaba un objeto."
                )
            run_id = item.get("run_id")
            usd = item.get("usd")
            recorded_at = item.get("recorded_at", "")
            note = item.get("note", "")
            if (
                not isinstance(run_id, str)
                or not run_id.strip()
                or isinstance(usd, bool)
                or not isinstance(usd, int | float)
                or not math.isfinite(usd)
                or usd < 0
            ):
                raise SpendLedgerCorruptedError(f"Entrada #{idx} corrupta en {self.path}: {item!r}")
            entries.append(
                SpendEntry(
                    run_id=run_id,
                    usd=float(usd),
                    recorded_at=str(recorded_at),
                    note=str(note),
                )
            )
        return entries

    def _write_entries(self, entries: list[SpendEntry]) -> float:
        total = round(sum(e.usd for e in entries), 6)
        payload = {
            "schema_version": SCHEMA_VERSION,
            "total_usd": total,
            "entries": [
                {
                    "run_id": e.run_id,
                    "usd": e.usd,
                    "recorded_at": e.recorded_at,
                    "note": e.note,
                }
                for e in entries
            ],
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # Escritura atómica para evitar corrupción ante Ctrl-C o cierre abrupto.
        fd, tmp_name = tempfile.mkstemp(
            dir=self.path.parent, prefix=f".{self.path.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, ensure_ascii=False)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return total

    def entries(self) -> list[SpendEntry]:
        return self._read_entries()

    def total_usd(self) -> float:
        return round(sum(e.usd for e in self._read_entries()), 6)

    def remaining_usd(self, budget: float) -> float:
        self._validate_budget(budget)
        return round(max(0.0, budget - self.total_usd()), 6)

    def add(self, run_id: str, usd: float, *, note: str = "") -> float:
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id no puede estar vacío.")
        if isinstance(usd, bool) or not isinstance(usd, int | float):
            raise ValueError(f"usd debe ser numérico, recibido: {usd!r}")
        if not math.isfinite(usd) or usd < 0:
            raise ValueError(f"usd debe ser finito y >= 0, recibido: {usd}")

        entries = self._read_entries()
        entries.append(
            SpendEntry(
                run_id=run_id.strip(),
                usd=round(float(usd), 6),
                recorded_at=datetime.now(UTC).isoformat(),
                note=note,
            )
        )
        return self._write_entries(entries)

    def check_or_raise(self, budget: float) -> float:
        self._validate_budget(budget)
        total = self.total_usd()
        if total >= budget:
            raise BudgetExceededError(
                f"Techo de gasto alcanzado: USD {total:.4f} >= USD {budget:.2f} "
                f"(registro: {self.path}). Se bloquea cualquier corrida de pago."
            )
        return round(budget - total, 6)

    def check_or_exit(self, budget: float, *, stream: TextIO | None = None) -> None:
        target = sys.stderr if stream is None else stream
        try:
            self.check_or_raise(budget)
        except (BudgetExceededError, SpendLedgerCorruptedError, ValueError) as exc:
            print(f"[BLOQUEO DE GASTO] {exc}", file=target)
            raise SystemExit(2) from exc

    @staticmethod
    def _validate_budget(budget: float) -> None:
        if isinstance(budget, bool) or not isinstance(budget, int | float):
            raise ValueError(f"budget debe ser numérico, recibido: {budget!r}")
        if not math.isfinite(budget) or budget <= 0:
            raise ValueError(f"budget debe ser finito y > 0, recibido: {budget}")
