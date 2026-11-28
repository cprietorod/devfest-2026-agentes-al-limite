"""Fixtures compartidos para las pruebas unitarias."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def sample_agents_registry(tmp_path: Path) -> Path:
    path = tmp_path / "agents.json"
    payload = {
        "project_id": "demo-project-test",
        "location": "us-central1",
        "caller_principals": [
            "user:presenter@example.com",
            "principal://agents.googleapis.com/projects/123/agents/triage",
        ],
        "agents": {
            "triage_agent": {
                "resource": "projects/demo-project-test/locations/us-central1/reasoningEngines/101",
                "principal": "principal://agents.googleapis.com/projects/123/agents/triage",
            },
            "research_agent": {
                "resource": "projects/demo-project-test/locations/us-central1/reasoningEngines/102",
                "principal": "principal://agents.googleapis.com/projects/123/agents/research",
            },
            "validator_finance_agent": {
                "resource": "projects/demo-project-test/locations/us-central1/reasoningEngines/103",
                "principal": "principal://agents.googleapis.com/projects/123/agents/validator",
            },
        },
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
