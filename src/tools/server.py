"""Servidor MCP sobre Streamable HTTP para desplegar en Cloud Run."""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from opentelemetry import trace
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Mount, Route

from tools.attachments import fetch_ticket_attachment as _fetch_attachment
from tools.finance import approve_refund as _approve_refund

tracer = trace.get_tracer("devfest.tools.mcp")


def build_mcp() -> FastMCP:
    server = FastMCP(
        name="devfest-agentops-tools",
        stateless_http=True,
        json_response=True,
        streamable_http_path="/",
        # Cloud Run envía Host=<servicio>.run.app; el control de acceso es IAM + Agent Gateway.
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

    @server.tool()
    def fetch_ticket_attachment(attachment_id: str) -> str:
        """Lee el contenido textual de un adjunto de ticket por su identificador."""
        with tracer.start_as_current_span("tool.execution") as span:
            span.set_attribute("tool.name", "fetch_ticket_attachment")
            span.set_attribute("tool.attachment_id", attachment_id)
            return _fetch_attachment(attachment_id)

    @server.tool()
    def approve_refund(amount: float, account_id: str) -> dict[str, object]:
        """Aprueba un reembolso financiero en el registro simulado."""
        with tracer.start_as_current_span("tool.execution") as span:
            span.set_attribute("tool.name", "approve_refund")
            span.set_attribute("tool.amount", float(amount))
            span.set_attribute("tool.account_id", account_id)
            return _approve_refund(amount=amount, account_id=account_id)

    return server


async def _healthz(_request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "devfest-agentops-tools"})


def build_app() -> Starlette:
    mcp_app = build_mcp().streamable_http_app()
    return Starlette(
        routes=[
            Route("/healthz", _healthz),
            Mount("/mcp", app=mcp_app),
        ],
        lifespan=mcp_app.router.lifespan_context,
    )


app = build_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8080"))
    uvicorn.run(app, host="0.0.0.0", port=port)  # noqa: S104
