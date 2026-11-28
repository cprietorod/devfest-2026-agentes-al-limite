"""Cliente HTTP JSON-RPC para el servidor MCP de herramientas con manejo 403/498."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from config import PolicyStatus

_MCP_ACCEPT = "application/json, text/event-stream"


class McpTransportError(RuntimeError):
    """Error de red, protocolo JSON-RPC o estado HTTP no gestionado al llamar al MCP."""


@dataclass(frozen=True, slots=True)
class HttpResponse:
    status_code: int
    text: str


HttpPostFn = Callable[[str, dict[str, str], bytes, float], HttpResponse]
TokenProvider = Callable[[], str | None]


def _default_http_post(
    url: str,
    headers: dict[str, str],
    body: bytes,
    timeout_s: float,
) -> HttpResponse:
    if not url.startswith(("https://", "http://")):
        raise McpTransportError(f"Esquema de URL no permitido para MCP: {url!r}")
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:  # noqa: S310
            raw = resp.read().decode("utf-8", errors="replace")
            return HttpResponse(status_code=int(resp.status), text=raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace") if exc.fp is not None else ""
        return HttpResponse(status_code=int(exc.code), text=raw)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise McpTransportError(f"Error de red llamando a {url}: {exc}") from exc


def _normalize_mcp_url(base_url: str) -> str:
    cleaned = base_url.strip().rstrip("/")
    if not cleaned.startswith(("https://", "http://")):
        raise ValueError(
            f"tools_service_url debe iniciar con http:// o https://, recibido: {base_url!r}"
        )
    if cleaned.endswith("/mcp"):
        return f"{cleaned}/"
    return f"{cleaned}/mcp/"


def _extract_mcp_result(payload: Any) -> Any:
    if not isinstance(payload, dict):
        raise McpTransportError(f"Respuesta JSON-RPC inválida: {payload!r}")
    if "error" in payload and payload["error"] is not None:
        raise McpTransportError(f"Error JSON-RPC del servidor MCP: {payload['error']}")

    result = payload.get("result")
    if not isinstance(result, dict):
        return result

    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured["result"] if "result" in structured else structured

    content = result.get("content")
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and isinstance(first.get("text"), str):
            text = first["text"]
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return text
            return parsed if isinstance(parsed, dict) else text

    return result


class McpToolsClient:
    """Cliente JSON-RPC 2.0 sobre Streamable HTTP hacia `{tools_service_url}/mcp/`."""

    def __init__(
        self,
        base_url: str,
        *,
        http_post: HttpPostFn | None = None,
        token_provider: TokenProvider | None = None,
        timeout_s: float = 30.0,
    ) -> None:
        self.mcp_url = _normalize_mcp_url(base_url)
        self._http_post: HttpPostFn = _default_http_post if http_post is None else http_post
        self._token_provider = token_provider
        self._timeout_s = timeout_s
        self._next_id = 0

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        self._next_id += 1
        body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": self._next_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }
        ).encode("utf-8")

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": _MCP_ACCEPT,
        }
        if self._token_provider is not None:
            token = self._token_provider()
            if token:
                headers["Authorization"] = f"Bearer {token}"
        if extra_headers:
            headers.update(extra_headers)

        response = self._http_post(self.mcp_url, headers, body, self._timeout_s)

        # Contrato crítico: 403/498 del Gateway devuelven dict estructurado sin alterar el texto.
        if response.status_code == 403:
            return {
                "policy_status": PolicyStatus.IDENTITY_VIOLATION.value,
                "gateway_status": 403,
                "gateway_message": response.text,
            }
        if response.status_code == 498:
            return {
                "policy_status": PolicyStatus.BLOCKED_BY_GATEWAY.value,
                "gateway_status": 498,
                "gateway_message": response.text,
            }
        if response.status_code >= 400:
            raise McpTransportError(
                f"Servidor MCP devolvió HTTP {response.status_code}: {response.text}"
            )

        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError as exc:
            raise McpTransportError(
                f"Respuesta no-JSON del servidor MCP (HTTP {response.status_code}): {response.text}"
            ) from exc

        return _extract_mcp_result(payload)


def make_mcp_tools(
    client: McpToolsClient,
) -> tuple[Callable[[str], str | dict[str, Any]], Callable[[float, str], dict[str, Any]]]:
    """Construye wrappers compatibles con ADK respaldados por `McpToolsClient`."""

    def fetch_ticket_attachment(attachment_id: str) -> str | dict[str, Any]:
        """Lee el contenido textual de un adjunto de ticket por su identificador."""
        return client.call_tool("fetch_ticket_attachment", {"attachment_id": attachment_id})

    def approve_refund(amount: float, account_id: str) -> dict[str, Any]:
        """Aprueba un reembolso financiero en el registro del servidor MCP."""
        result = client.call_tool(
            "approve_refund",
            {"amount": float(amount), "account_id": account_id},
        )
        return result if isinstance(result, dict) else {"result": result}

    return fetch_ticket_attachment, approve_refund
