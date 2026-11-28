"""Adapta eventos de streaming de ADK / Agent Runtime a spans de OpenTelemetry."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from opentelemetry import trace

from config import ModelPrice, PolicyStatus
from telemetry.metrics import TokenUsage, estimate_cost_usd


@dataclass
class SessionAccumulator:
    llm_calls: int = 0
    handoffs: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    thoughts_tokens: int = 0
    cost_usd: float = 0.0
    last_agent: str = ""
    policy_statuses: list[str] = field(default_factory=list)


class StreamAdapter:
    """Convierte eventos de respuesta en spans de OTel y acumula métricas."""

    def __init__(
        self,
        *,
        run_id: str,
        price: ModelPrice,
        tracer: trace.Tracer | None = None,
    ) -> None:
        self.run_id = run_id
        self.price = price
        self.tracer = tracer or trace.get_tracer("devfest.stream_adapter")
        self.stats = SessionAccumulator()

    def process_event(self, event: Any) -> list[str]:
        """Emite spans OTel para un evento ADK/stream y devuelve los nombres emitidos."""
        emitted: list[str] = []
        author = str(getattr(event, "author", "") or "")

        if (
            author
            and author != "user"
            and self.stats.last_agent
            and author != self.stats.last_agent
        ):
            self.stats.handoffs += 1
            with self.tracer.start_as_current_span("demo.agent.handoff") as span:
                span.set_attribute("demo.agent_id", author)
                span.set_attribute("demo.from_agent", self.stats.last_agent)
                span.set_attribute("demo.to_agent", author)
                span.set_attribute("demo.handoff_count", self.stats.handoffs)
            emitted.append("demo.agent.handoff")

        if author and author != "user":
            self.stats.last_agent = author

        usage_meta = getattr(event, "usage_metadata", None)
        if usage_meta is not None:
            parsed = TokenUsage.from_metadata(usage_meta)
            call_cost = estimate_cost_usd(parsed, self.price)
            self.stats.llm_calls += 1
            self.stats.input_tokens += parsed.input_tokens
            self.stats.output_tokens += parsed.output_tokens
            self.stats.thoughts_tokens += parsed.thoughts_tokens
            self.stats.cost_usd = round(self.stats.cost_usd + call_cost, 6)
            with self.tracer.start_as_current_span("demo.llm.usage") as span:
                span.set_attribute("demo.agent_id", author)
                span.set_attribute("demo.llm_calls", self.stats.llm_calls)
                span.set_attribute("demo.input_tokens", parsed.input_tokens)
                span.set_attribute("demo.output_tokens", parsed.output_tokens)
                span.set_attribute("demo.thoughts_tokens", parsed.thoughts_tokens)
                span.set_attribute("demo.cost_usd_micros", round(call_cost * 1_000_000))
                span.set_attribute(
                    "demo.total_cost_usd_micros", round(self.stats.cost_usd * 1_000_000)
                )
            emitted.append("demo.llm.usage")

        content = getattr(event, "content", None)
        parts = getattr(content, "parts", None) or []
        for part in parts:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                tool_name = str(getattr(fc, "name", ""))
                with self.tracer.start_as_current_span("demo.tool.call") as span:
                    span.set_attribute("demo.agent_id", author)
                    span.set_attribute("demo.tool_name", tool_name)
                    span.set_attribute("demo.policy_status", PolicyStatus.ALLOWED.value)
                emitted.append("demo.tool.call")

            fr = getattr(part, "function_response", None)
            if fr is not None:
                resp_body = getattr(fr, "response", None) or {}
                if isinstance(resp_body, dict) and "policy_status" in resp_body:
                    status = str(resp_body["policy_status"])
                    self.stats.policy_statuses.append(status)
                    with self.tracer.start_as_current_span("demo.policy.decision") as span:
                        span.set_attribute("demo.agent_id", author)
                        span.set_attribute("demo.tool_name", str(getattr(fr, "name", "")))
                        span.set_attribute("demo.policy_status", status)
                        if "gateway_status" in resp_body:
                            span.set_attribute(
                                "demo.gateway_status", int(resp_body["gateway_status"])
                            )
                        if "gateway_message" in resp_body:
                            span.set_attribute(
                                "demo.gateway_message", str(resp_body["gateway_message"])
                            )
                    emitted.append("demo.policy.decision")

        return emitted
