"""Definición del agente de triage y fábrica del equipo local de 3 agentes."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from google.adk.agents import LlmAgent

from agents.remote_a2a import build_remote_triage_team
from agents.research_agent import build_research_agent
from agents.validator_finance_agent import build_validator_agent
from config import DEFAULT_MODEL_NAME, Settings
from tools.client import McpToolsClient

TRIAGE_INSTRUCTION = (
    "Eres triage_agent. No tienes herramientas de negocio. Clasifica el ticket y "
    "transfiere inmediatamente a research_agent cuando haya adjuntos o investigación "
    "pendiente, o a validator_finance_agent si ya está listo para aprobación."
)


def build_triage_agent(
    model: Any = None,
    sub_agents: Sequence[Any] | None = None,
    *,
    settings: Settings | None = None,
    research_url: str | None = None,
    validator_url: str | None = None,
) -> LlmAgent:
    """Construye ``triage_agent`` con sub-agentes inyectables, remotos A2A o locales."""
    if sub_agents is None and research_url and validator_url:
        return build_remote_triage_team(
            settings or Settings(),
            research_url=research_url,
            validator_url=validator_url,
            model=model,
        )
    resolved_model = DEFAULT_MODEL_NAME if model is None else model
    resolved_sub_agents = (
        [
            build_research_agent(model=resolved_model),
            build_validator_agent(model=resolved_model),
        ]
        if sub_agents is None
        else list(sub_agents)
    )
    return LlmAgent(
        name="triage_agent",
        model=resolved_model,
        description="Clasifica tickets de soporte y deriva al especialista adecuado.",
        instruction=TRIAGE_INSTRUCTION,
        sub_agents=resolved_sub_agents,
    )


def build_local_team(
    model: Any = None,
    tools_research: Sequence[Any] | None = None,
    tools_validator: Sequence[Any] | None = None,
    *,
    mcp_client: McpToolsClient | None = None,
) -> LlmAgent:
    """Construye el equipo completo local (triage -> research / validator)."""
    resolved_model = DEFAULT_MODEL_NAME if model is None else model
    research = build_research_agent(
        model=resolved_model,
        tools=tools_research,
        mcp_client=mcp_client,
    )
    validator = build_validator_agent(
        model=resolved_model,
        tools=tools_validator,
        mcp_client=mcp_client,
    )
    return build_triage_agent(model=resolved_model, sub_agents=[research, validator])
