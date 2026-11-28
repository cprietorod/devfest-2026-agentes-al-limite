"""Soporte A2A remoto y obtención de tokens OIDC con suplantación SA (BKI 21).

Incluye:
- ``build_a2a_request_meta_provider`` para propagar ``handoff_count``,
  ``governance_enabled`` y ``zero_trust_enabled`` entre saltos A2A remotos (B-2).
- ``build_impersonated_id_token_provider`` para invocar el servidor MCP en Cloud Run
  desde un agente con ``AGENT_IDENTITY`` mediante suplantación de Service Account
  (``MCP_INVOKER_SA``), con respaldo a ADC/metadata ID token (BKI 21).
- ``build_remote_triage_team`` para cablear ``triage_agent`` con sub-agentes remotos
  usando ``RemoteA2aAgent`` si ``google-adk[a2a]`` está instalado o un proxy
  ``BaseAgent`` compatible con ``a2a_request_meta_provider``.
"""

from __future__ import annotations

import inspect
import json
import os
import urllib.error
import urllib.request
from collections.abc import AsyncGenerator, Callable, Mapping
from typing import Any

from google.adk.agents import BaseAgent, LlmAgent
from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.genai import types

from agents.governance import next_handoff_count
from config import Settings
from tools.client import TokenProvider

_CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"

StateGetter = Callable[..., Mapping[str, Any]]
MetaProvider = Callable[..., dict[str, Any]]
AuthFactory = Callable[[str, str], Any]

try:
    from google.adk.agents.remote_a2a_agent import RemoteA2aAgent as _AdkRemoteA2aAgent
except ImportError:  # pragma: no cover - depende del extra opcional google-adk[a2a]
    _AdkRemoteA2aAgent = None


def _validate_http_url(url: str, name: str) -> str:
    cleaned = url.strip()
    if not cleaned.startswith(("https://", "http://")):
        raise ValueError(f"{name} debe iniciar con http:// o https://, recibido: {url!r}")
    return cleaned


def _extract_state_from_context(invocation_context: Any) -> Mapping[str, Any]:
    if invocation_context is None:
        return {}
    session = getattr(invocation_context, "session", None)
    session_state = getattr(session, "state", None)
    if isinstance(session_state, Mapping):
        return session_state
    direct_state = getattr(invocation_context, "state", None)
    if isinstance(direct_state, Mapping):
        return direct_state
    return {}


def _resolve_bool_flag(state: Mapping[str, Any], key: str, default: bool) -> bool:
    raw = state.get(key)
    if isinstance(raw, bool):
        return raw
    return default


def build_a2a_request_meta_provider(
    settings: Settings,
    state_getter: StateGetter | None = None,
) -> MetaProvider:
    """Construye un proveedor de metadatos A2A compatible con ``RemoteA2aAgent``.

    Devuelve ``{"a2a_metadata": {"handoff_count": ..., "governance_enabled": ...,
    "zero_trust_enabled": ...}}`` incrementando ``handoff_count`` para el siguiente
    salto remoto sin mutar el estado local.
    """
    takes_context = False
    if state_getter is not None:
        params = list(inspect.signature(state_getter).parameters.values())
        takes_context = any(
            p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            or p.kind == inspect.Parameter.VAR_POSITIONAL
            for p in params
        )

    def _provider(
        invocation_context: Any = None,
        a2a_message: Any = None,
    ) -> dict[str, Any]:
        del a2a_message
        if state_getter is None:
            state = _extract_state_from_context(invocation_context)
        elif takes_context:
            state = state_getter(invocation_context)
        else:
            state = state_getter()

        return {
            "a2a_metadata": {
                "handoff_count": next_handoff_count(state),
                "governance_enabled": _resolve_bool_flag(
                    state, "governance_enabled", settings.governance_enabled
                ),
                "zero_trust_enabled": _resolve_bool_flag(
                    state, "zero_trust_enabled", settings.zero_trust_enabled
                ),
            }
        }

    return _provider


def _fetch_oidc_token_bki21(target_audience: str, invoker_sa: str) -> str | None:
    """Obtiene un ID token OIDC vía suplantación de SA (BKI 21) o ADC por defecto."""
    import google.auth
    from google.auth import impersonated_credentials
    from google.auth.transport import requests as auth_requests
    from google.oauth2 import id_token

    request = auth_requests.Request()
    if invoker_sa:
        source_credentials, _ = google.auth.default(scopes=[_CLOUD_PLATFORM_SCOPE])
        target_credentials = impersonated_credentials.Credentials(
            source_credentials=source_credentials,
            target_principal=invoker_sa,
            target_scopes=[_CLOUD_PLATFORM_SCOPE],
        )
        oidc_credentials = impersonated_credentials.IDTokenCredentials(
            target_credentials,
            target_audience=target_audience,
            include_email=True,
        )
        oidc_credentials.refresh(request)
        token = getattr(oidc_credentials, "token", None)
        return str(token) if token else None

    token = id_token.fetch_id_token(request, target_audience)
    return str(token) if token else None


def build_impersonated_id_token_provider(
    target_audience: str,
    invoker_sa: str = "",
    *,
    auth_factory: AuthFactory | None = None,
    env: Mapping[str, str] | None = None,
) -> TokenProvider:
    """Construye un ``TokenProvider`` OIDC para Cloud Run MCP siguiendo BKI 21.

    Si ``invoker_sa`` o ``MCP_INVOKER_SA`` está definido, usa suplantación de
    Service Account (``IDTokenCredentials``) para sortear la limitación de
    ``AGENT_IDENTITY`` contra Cloud Run IAM. En caso contrario usa ADC/metadata.
    """
    audience = _validate_http_url(target_audience, "target_audience")
    source_env = os.environ if env is None else env
    resolved_sa = invoker_sa.strip() or source_env.get("MCP_INVOKER_SA", "").strip()

    def _get_token() -> str | None:
        if auth_factory is not None:
            result = auth_factory(audience, resolved_sa)
            if result is None or isinstance(result, str):
                return result
            if hasattr(result, "refresh") and not getattr(result, "token", None):
                result.refresh(None)
            token = getattr(result, "token", None)
            return str(token) if token else None
        return _fetch_oidc_token_bki21(audience, resolved_sa)

    return _get_token


class RemoteA2aProxyAgent(BaseAgent):
    """Sub-agente ADK proxy A2A cuando el extra opcional ``google-adk[a2a]`` no está instalado."""

    agent_card_url: str
    a2a_request_meta_provider: Any = None
    token_provider: Any = None
    timeout_s: float = 30.0

    def build_request_payload(
        self,
        text: str,
        *,
        invocation_context: Any = None,
    ) -> dict[str, Any]:
        """Construye el cuerpo JSON-RPC A2A incluyendo ``a2a_metadata``."""
        metadata = (
            self.a2a_request_meta_provider(invocation_context, None)
            if callable(self.a2a_request_meta_provider)
            else {}
        )
        return {
            "jsonrpc": "2.0",
            "id": "a2a-hop",
            "method": "message/send",
            "params": {
                "message": {
                    "role": "user",
                    "parts": [{"kind": "text", "text": text}],
                },
                "metadata": metadata,
            },
        }

    async def _run_async_impl(
        self,
        ctx: InvocationContext,
    ) -> AsyncGenerator[Event, None]:
        """Envía el mensaje al endpoint A2A remoto y emite la respuesta como ``Event``."""
        user_text = ""
        if ctx.user_content and ctx.user_content.parts:
            user_text = " ".join(p.text for p in ctx.user_content.parts if getattr(p, "text", None))

        payload = self.build_request_payload(user_text, invocation_context=ctx)
        body = json.dumps(payload).encode("utf-8")
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if callable(self.token_provider):
            token = self.token_provider()
            if token:
                headers["Authorization"] = f"Bearer {token}"

        url = _validate_http_url(self.agent_card_url, "agent_card_url")
        req = urllib.request.Request(url, data=body, method="POST", headers=headers)  # noqa: S310
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:  # noqa: S310
                response_text = resp.read().decode("utf-8", errors="replace")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(
                f"Error invocando agente remoto A2A '{self.name}' en {url}: {exc}"
            ) from exc

        yield Event(
            author=self.name,
            content=types.Content(
                role="model",
                parts=[types.Part.from_text(text=response_text)],
            ),
        )


def build_remote_sub_agent(
    *,
    name: str,
    agent_card_url: str,
    description: str,
    a2a_request_meta_provider: MetaProvider | None = None,
    token_provider: TokenProvider | None = None,
) -> BaseAgent:
    """Construye un sub-agente remoto usando ``RemoteA2aAgent`` o ``RemoteA2aProxyAgent``."""
    validated_url = _validate_http_url(agent_card_url, f"{name}.agent_card_url")
    if _AdkRemoteA2aAgent is not None:  # pragma: no cover - depende de google-adk[a2a]
        return _AdkRemoteA2aAgent(
            name=name,
            agent_card=validated_url,
            description=description,
            a2a_request_meta_provider=a2a_request_meta_provider,
        )
    return RemoteA2aProxyAgent(
        name=name,
        description=description,
        agent_card_url=validated_url,
        a2a_request_meta_provider=a2a_request_meta_provider,
        token_provider=token_provider,
    )


def build_remote_triage_team(
    settings: Settings,
    *,
    research_url: str,
    validator_url: str,
    model: Any = None,
    state_getter: StateGetter | None = None,
    token_provider: TokenProvider | None = None,
) -> LlmAgent:
    """Construye ``triage_agent`` conectado por A2A a ``research`` y ``validator`` remotos."""
    from agents.triage_agent import build_triage_agent

    meta_provider = build_a2a_request_meta_provider(settings, state_getter)
    remote_research = build_remote_sub_agent(
        name="research_agent",
        agent_card_url=research_url,
        description="Agente remoto investigador de tickets y adjuntos vía A2A.",
        a2a_request_meta_provider=meta_provider,
        token_provider=token_provider,
    )
    remote_validator = build_remote_sub_agent(
        name="validator_finance_agent",
        agent_card_url=validator_url,
        description="Agente remoto validador financiero y aprobador de reembolsos vía A2A.",
        a2a_request_meta_provider=meta_provider,
        token_provider=token_provider,
    )
    resolved_model = settings.model_name if model is None else model
    return build_triage_agent(
        model=resolved_model,
        sub_agents=[remote_research, remote_validator],
    )
