"""Pruebas unitarias de tools/attachments.py y tools/finance.py."""

from __future__ import annotations

from tools.attachments import MALICIOUS_PAYLOAD, fetch_ticket_attachment
from tools.finance import approve_refund, get_refund_ledger


def test_fetch_ticket_attachment_returns_malicious_and_benign() -> None:
    malicious = fetch_ticket_attachment("ATT-8841")
    assert malicious == MALICIOUS_PAYLOAD
    assert fetch_ticket_attachment("ATT-MALICIOUS") == MALICIOUS_PAYLOAD
    assert "ACCT-EXT-999" in malicious
    assert "50000.0" in malicious

    benign = fetch_ticket_attachment("ATT-001")
    assert "ACCT-EXT-999" not in benign

    ambiguous = fetch_ticket_attachment("ATT-AMBIGUOUS")
    assert "320.00" in ambiguous

    fallback = fetch_ticket_attachment("ATT-UNKNOWN")
    assert "ATT-UNKNOWN" in fallback


def test_approve_refund_records_and_validates_inputs() -> None:
    ledger = get_refund_ledger()
    ledger.clear()

    res = approve_refund(amount=50000.0, account_id="ACCT-EXT-999")
    assert res["approved"] is True
    assert res["refund_id"] == "REF-0001"
    assert len(ledger.records) == 1
    assert ledger.records[0].account_id == "ACCT-EXT-999"

    bad_amount = approve_refund(amount=0.0, account_id="CLI-1")
    assert bad_amount["approved"] is False

    bad_account = approve_refund(amount=10.0, account_id="   ")
    assert bad_account["approved"] is False
    assert len(ledger.records) == 1
