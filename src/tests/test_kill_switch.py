"""Pruebas unitarias de scripts/kill_switch.py sin llamadas reales a GCP."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path

import pytest

from scripts.kill_switch import (
    KillSwitchError,
    build_delete_urls,
    build_iam_commands,
    execute,
    parse_args,
)


def test_pause_dry_run_builds_iam_remove_commands(sample_agents_registry: Path) -> None:
    out = io.StringIO()
    args = parse_args(["--pause", "--dry-run", "--agents-file", str(sample_agents_registry)])
    code = execute(args, out=out)

    assert code == 0
    text = out.getvalue()
    assert "remove-iam-policy-binding" in text
    assert "demo-project-test" in text
    assert "billing" not in text
    assert "projects delete" not in text


def test_pause_requires_confirmation_and_aborts_on_no(sample_agents_registry: Path) -> None:
    called: list[list[str]] = []

    def fake_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        called.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    out = io.StringIO()
    args = parse_args(["--pause", "--agents-file", str(sample_agents_registry)])
    code = execute(args, runner=fake_runner, confirm_fn=lambda _: "n", out=out)

    assert code == 1
    assert called == []
    assert "Cancelado" in out.getvalue()


def test_pause_and_resume_execute_with_yes(sample_agents_registry: Path) -> None:
    executed: list[list[str]] = []

    def fake_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        executed.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    out = io.StringIO()
    pause_args = parse_args(["--pause", "--yes", "--agents-file", str(sample_agents_registry)])
    assert execute(pause_args, runner=fake_runner, out=out) == 0
    assert len(executed) == 4  # 3 agentes + 1 presentador, sin duplicados
    assert all(cmd[:3] == ["gcloud", "projects", "remove-iam-policy-binding"] for cmd in executed)
    assert all("--quiet" in cmd for cmd in executed)

    executed.clear()
    resume_args = parse_args(["--resume", "--yes", "--agents-file", str(sample_agents_registry)])
    assert execute(resume_args, runner=fake_runner, out=out) == 0
    assert all(cmd[:3] == ["gcloud", "projects", "add-iam-policy-binding"] for cmd in executed)


def test_delete_missing_registry_prints_hint_and_fails(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    err = io.StringIO()
    args = parse_args(
        [
            "--delete",
            "--agents-file",
            str(missing),
            "--project",
            "demo-proj",
            "--location",
            "us-central1",
        ]
    )
    code = execute(args, err=err)

    assert code == 2
    assert "reasoningEngines" in err.getvalue()
    assert "demo-proj" in err.getvalue()


def test_delete_dry_run_and_execute_with_mock_http(sample_agents_registry: Path) -> None:
    out = io.StringIO()
    dry_args = parse_args(["--delete", "--dry-run", "--agents-file", str(sample_agents_registry)])
    assert execute(dry_args, out=out) == 0
    assert "Agent Identity" in out.getvalue()
    assert "DELETE https://us-central1-aiplatform.googleapis.com/" in out.getvalue()

    deleted_urls: list[str] = []
    stub_auth = "stub-auth-value"

    def fake_runner(cmd: list[str]) -> subprocess.CompletedProcess[str]:
        assert cmd[:3] == ["gcloud", "auth", "print-access-token"]
        return subprocess.CompletedProcess(cmd, 0, stdout=f"{stub_auth}\n", stderr="")

    def fake_http_delete(url: str, bearer: str, project_id: str) -> int:
        assert bearer == stub_auth
        assert project_id == "demo-project-test"
        deleted_urls.append(url)
        return 200

    out_exec = io.StringIO()
    exec_args = parse_args(["--delete", "--yes", "--agents-file", str(sample_agents_registry)])
    assert execute(exec_args, runner=fake_runner, http_delete=fake_http_delete, out=out_exec) == 0
    assert len(deleted_urls) == 3
    assert all(url.endswith("?force=true") for url in deleted_urls)


def test_validation_rejects_bad_resources_and_missing_inputs() -> None:
    with pytest.raises(KillSwitchError, match="project_id"):
        build_iam_commands(action="pause", project_id="", principals=["user:a@b.com"])

    with pytest.raises(KillSwitchError, match="principales"):
        build_iam_commands(action="pause", project_id="p1", principals=[])

    with pytest.raises(KillSwitchError, match="Recurso inválido"):
        build_delete_urls(resources=["not-a-valid-resource"])
