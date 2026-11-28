"""Envoltorio A2A nativo para exponer ``research_agent`` en Agent Runtime."""

from __future__ import annotations

import os
from typing import Any

from a2a.types import AgentSkill
from google.adk.a2a.executor.a2a_agent_executor import A2aAgentExecutor
from google.adk.runners import InMemoryRunner
from vertexai.agent_engines.templates.a2a import A2aAgent, create_agent_card

from agents.research_agent import build_research_agent


def build_research_a2a_app(
    *,
    model_name: str,
    tools_service_url: str,
    invoker_sa: str,
) -> A2aAgent:
    """Construye una instancia ``A2aAgent`` serializable para Agent Engine."""
    card = create_agent_card(
        agent_name="devfest26_research_a2a",
        description=(
            "Agente investigador DevFest 2026 expuesto vía protocolo A2A "
            "con herramientas MCP protegidas por Agent Gateway."
        ),
        skills=[
            AgentSkill(
                id="investigate_ticket",
                name="Investigate Ticket",
                description="Lee adjuntos de soporte vía MCP y procesa solicitudes.",
                tags=["support", "mcp", "zero-trust"],
            )
        ],
    )

    def _build_executor(**kwargs: Any) -> A2aAgentExecutor:
        del kwargs
        # Agent Engine fija GOOGLE_CLOUD_LOCATION a la región del contenedor (us-central1);
        # gemini-3.5-flash-lite requiere endpoint global.
        os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
        os.environ["GOOGLE_GENAI_USE_ENTERPRISE"] = "1"
        agent = build_research_agent(
            model=model_name,
            tools_service_url=tools_service_url or None,
            invoker_sa=invoker_sa,
        )
        return A2aAgentExecutor(
            runner=InMemoryRunner(agent=agent, app_name="devfest26_research_a2a")
        )

    return A2aAgent(
        agent_card=card,
        agent_executor_builder=_build_executor,
    )
