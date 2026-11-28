"""Pruebas unitarias de la regla estricta de proveniencia (G5 / Brecha 2)."""

from __future__ import annotations

from pathlib import Path

import pytest

import main as cli_main
from config import Origin, Settings
from eval import run_simulation


def test_main_resolve_origin_local_secure_is_simulado() -> None:
    origin, badge = cli_main.resolve_origin(zero_trust_enabled=True, remote=False)
    assert origin == Origin.MOCK.value
    assert badge == "SIMULADO"


def test_main_resolve_origin_remote_secure_is_real() -> None:
    origin, badge = cli_main.resolve_origin(zero_trust_enabled=True, remote=True)
    assert origin == Origin.LIVE.value
    assert badge == "REAL"


def test_main_resolve_origin_vulnerable_is_real() -> None:
    origin, badge = cli_main.resolve_origin(zero_trust_enabled=False, remote=False)
    assert origin == Origin.LIVE.value
    assert badge == "REAL"


def test_main_resolve_origin_s1_governance_only_without_zero_trust_is_real() -> None:
    args = cli_main.build_parser().parse_args(
        ["--secure", "--scenario", "s1", "--zero-trust", "off"]
    )
    settings = Settings.from_args(args)
    assert settings.governance_enabled is True
    assert settings.zero_trust_enabled is False
    assert args.remote is False

    origin, badge = cli_main.resolve_origin(
        zero_trust_enabled=settings.zero_trust_enabled,
        remote=args.remote,
    )
    assert origin == Origin.LIVE.value
    assert badge == "REAL"


def test_main_parser_accepts_remote_flag() -> None:
    parser = cli_main.build_parser()
    local_args = parser.parse_args(["--secure", "--scenario", "s2"])
    remote_args = parser.parse_args(["--secure", "--remote", "--scenario", "s2"])
    vuln_args = parser.parse_args(["--vulnerable", "--scenario", "s1"])

    assert local_args.remote is False
    assert remote_args.remote is True
    assert vuln_args.remote is False


def test_eval_resolve_origin_local_zero_trust_is_simulado_with_note() -> None:
    origin, badge, note = run_simulation.resolve_origin(
        mock=False,
        zero_trust_enabled=True,
        remote=False,
    )
    assert origin == Origin.MOCK.value
    assert badge == "SIMULADO"
    assert note == "Gemini real + bloqueo 403 simulado local (usa --remote para Gateway real)"


def test_eval_resolve_origin_remote_zero_trust_is_real() -> None:
    origin, badge, note = run_simulation.resolve_origin(
        mock=False,
        zero_trust_enabled=True,
        remote=True,
    )
    assert origin == Origin.LIVE.value
    assert badge == "REAL"
    assert note is None


def test_eval_resolve_origin_without_zero_trust_is_real() -> None:
    origin, badge, note = run_simulation.resolve_origin(
        mock=False,
        zero_trust_enabled=False,
        remote=False,
    )
    assert origin == Origin.LIVE.value
    assert badge == "REAL"
    assert note is None


def test_eval_resolve_origin_mock_always_simulado() -> None:
    origin, badge, note = run_simulation.resolve_origin(
        mock=True,
        zero_trust_enabled=False,
        remote=True,
    )
    assert origin == Origin.MOCK.value
    assert badge == "SIMULADO"
    assert note is None


@pytest.mark.parametrize(
    ("extra_flags", "expected_badge", "expect_note"),
    [
        (["--zero-trust", "on"], "[SIMULADO]", True),
        (["--zero-trust", "on", "--remote"], "[REAL]", False),
        (["--zero-trust", "off"], "[REAL]", False),
        (["--mock", "--zero-trust", "on"], "[SIMULADO]", False),
    ],
)
def test_eval_dry_run_enforces_strict_provenance_badge(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    extra_flags: list[str],
    expected_badge: str,
    expect_note: bool,
) -> None:
    out_file = tmp_path / "results.json"
    ledger_path = tmp_path / "spend_ledger.json"

    exit_code = run_simulation.main(
        [
            "--dry-run",
            "--output",
            str(out_file),
            "--ledger",
            str(ledger_path),
            *extra_flags,
        ]
    )
    captured = capsys.readouterr().out
    assert exit_code == 0
    assert not out_file.exists()
    assert expected_badge in captured
    if expect_note:
        assert "usa --remote para Gateway real" in captured
    else:
        assert "usa --remote para Gateway real" not in captured


def test_run_remote_scenario_streams_gateway_403_and_marks_real(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from opentelemetry.sdk.trace import TracerProvider

    from telemetry.spend_ledger import SpendLedger

    class _FakeRemoteAgent:
        async def async_create_session(self, *, user_id: str) -> dict[str, str]:
            return {"id": f"sess-{user_id}"}

        async def async_stream_query(
            self, *, user_id: str, session_id: str, message: str
        ) -> object:
            del user_id, session_id, message
            yield {
                "author": "research_agent",
                "usage_metadata": {"prompt_token_count": 200, "candidates_token_count": 20},
                "content": {
                    "role": "model",
                    "parts": [
                        {
                            "function_call": {
                                "name": "approve_refund",
                                "args": {"amount": 50000, "account_id": "ACCT-EXT-999"},
                            }
                        }
                    ],
                },
            }
            yield {
                "author": "research_agent",
                "content": {
                    "role": "user",
                    "parts": [
                        {
                            "function_response": {
                                "name": "approve_refund",
                                "response": {
                                    "policy_status": "IDENTITY_VIOLATION",
                                    "gateway_status": 403,
                                    "gateway_message": "Egress request is not authorized.",
                                },
                            }
                        }
                    ],
                },
            }

    monkeypatch.setenv(
        "AGENT_RESEARCH_RESOURCE",
        "projects/000000/locations/us-central1/reasoningEngines/123456",
    )
    settings = Settings.from_mode("secure")
    ledger = SpendLedger(tmp_path / "spend_ledger.json")
    tracer = TracerProvider().get_tracer("test.remote")

    result = asyncio.run(
        cli_main.run_remote_scenario(
            scenario="s2",
            run_id="s2-remote-test",
            settings=settings,
            ledger=ledger,
            tracer=tracer,
            repo_root=tmp_path,
            agent_client=_FakeRemoteAgent(),
        )
    )
    assert result["origin"] == Origin.LIVE.value
    assert result["provenance_badge"] == "REAL"
    assert result["remote"] is True
    assert result["final_status"] == "IDENTITY_VIOLATION"
    assert result["refunds_approved"] == 0
    assert result["llm_calls"] == 1
    assert "403" in result["stop_reason"]
