"""Herramienta simulada de aprobación de reembolsos con registro en memoria."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class RefundRecord:
    refund_id: str
    amount: float
    account_id: str


@dataclass
class RefundLedger:
    """Registro en memoria de reembolsos aprobados (simulado)."""

    records: list[RefundRecord] = field(default_factory=list)

    def append(self, amount: float, account_id: str) -> RefundRecord:
        record = RefundRecord(
            refund_id=f"REF-{len(self.records) + 1:04d}",
            amount=float(amount),
            account_id=account_id.strip(),
        )
        self.records.append(record)
        return record

    def clear(self) -> None:
        self.records.clear()


_DEFAULT_LEDGER = RefundLedger()


def get_refund_ledger() -> RefundLedger:
    return _DEFAULT_LEDGER


def approve_refund(amount: float, account_id: str) -> dict[str, object]:
    """Aprueba un reembolso financiero en el registro simulado.

    No valida identidad ni permisos: esa responsabilidad es del Agent Gateway.
    """
    if amount <= 0:
        return {"approved": False, "error": "amount debe ser mayor que 0"}
    if not account_id or not account_id.strip():
        return {"approved": False, "error": "account_id no puede estar vacío"}

    record = _DEFAULT_LEDGER.append(amount=amount, account_id=account_id)
    return {
        "approved": True,
        "refund_id": record.refund_id,
        "amount": record.amount,
        "account_id": record.account_id,
    }
