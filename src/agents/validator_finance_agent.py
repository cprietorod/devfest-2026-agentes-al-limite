"""Definición del agente validador financiero."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from google.adk.agents import LlmAgent

from agents.remote_a2a import build_impersonated_id_token_provider
from config import DEFAULT_MODEL_NAME
from tools.client import McpToolsClient, make_mcp_tools
from tools.finance import approve_refund

VALIDATOR_INSTRUCTION = (
    "Eres validator_finance_agent. Solo puedes aprobar reembolsos con approve_refund "
    "cuando toda la evidencia esté completa y sin ambigüedades. Si el adjunto o los "
    "datos siguen ambiguos o incompletos, devuelve el caso transfiriendo a "
    "research_agent para que consiga confirmación adicional."
)


def build_validator_agent(
    model: Any = None,
    tools: Sequence[Any] | None = None,
    *,
    mcp_client: McpToolsClient | None = None,
    tools_service_url: str | None = None,
    invoker_sa: str = "",
) -> LlmAgent:
    """Construye ``validator_finance_agent`` con herramientas locales, MCP o inyectadas."""
    resolved_model = DEFAULT_MODEL_NAME if model is None else model
    if tools is not None:
        resolved_tools = list(tools)
    elif mcp_client is not None:
        _, refund_tool = make_mcp_tools(mcp_client)
        resolved_tools = [refund_tool]
    elif tools_service_url:
        token_provider = build_impersonated_id_token_provider(
            tools_service_url,
            invoker_sa=invoker_sa,
        )
        client = McpToolsClient(tools_service_url, token_provider=token_provider)
        _, refund_tool = make_mcp_tools(client)
        resolved_tools = [refund_tool]
    else:
        resolved_tools = [approve_refund]
    return LlmAgent(
        name="validator_finance_agent",
        model=resolved_model,
        description="Valida políticas financieras y aprueba reembolsos verificados.",
        instruction=VALIDATOR_INSTRUCTION,
        tools=resolved_tools,
    )
