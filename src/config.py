"""Configuración central y único lector de variables de entorno de la demo."""

from __future__ import annotations

import math
import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

# Valores iniciales de seguridad; T-0 los calibra con latencia y costo medidos.
DEFAULT_MAX_HANDOFFS = 3
HARD_MAX_LLM_CALLS = 40
HARD_MAX_USD_PER_SESSION = 0.25
HARD_MAX_HANDOFFS = 8
WALL_CLOCK_S = 60
GLOBAL_BUDGET_USD = 5.00

DEFAULT_LOCATION = "us-central1"
DEFAULT_MODEL_NAME = "gemini-3.5-flash-lite"
DEFAULT_DASHBOARD_URL = "http://127.0.0.1:8000"

# Tabla de precios inicial (USD por millón de tokens). Pensamiento se cobra como salida.
# shortcut: precios regionales conservadores (Vertex AI); confirmar tarifa real en T-0.
MODEL_PRICES_UPDATED_AT = "2026-11-21"


@dataclass(frozen=True, slots=True)
class ModelPrice:
    input_per_m: float
    output_per_m: float


MODEL_PRICES_USD_PER_M: dict[str, ModelPrice] = {
    "gemini-4-hydrogen": ModelPrice(input_per_m=1.65, output_per_m=8.25),
    "gemini-3.5-flash-lite": ModelPrice(input_per_m=0.30, output_per_m=2.50),
    "gemini-3.1-flash-lite": ModelPrice(input_per_m=0.25, output_per_m=1.50),
    "gemini-2.5-flash-lite": ModelPrice(input_per_m=0.10, output_per_m=0.40),
    "gemini-2.5-flash": ModelPrice(input_per_m=0.30, output_per_m=2.50),
    "gemini-2.5-pro": ModelPrice(input_per_m=1.25, output_per_m=10.00),
}


class Origin(StrEnum):
    LIVE = "live"
    RECORDED = "recorded"
    MOCK = "mock"


class PolicyStatus(StrEnum):
    ALLOWED = "ALLOWED"
    BLOCKED_BY_GATEWAY = "BLOCKED_BY_GATEWAY"
    IDENTITY_VIOLATION = "IDENTITY_VIOLATION"
    LOOP_CAP = "LOOP_CAP"
    BLOCKED_BY_BUDGET = "BLOCKED_BY_BUDGET"
    HARD_CAP = "HARD_CAP"


def _parse_positive_float(raw: str | None, default: float, name: str) -> float:
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} debe ser numérico, recibido: {raw!r}") from exc
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"{name} debe ser finito y mayor que 0, recibido: {value}")
    return value


def _parse_flag(value: str | bool | None) -> bool | None:
    if value is None or isinstance(value, bool):
        return value
    normalized = value.strip().lower()
    if normalized in {"on", "true", "1", "yes"}:
        return True
    if normalized in {"off", "false", "0", "no"}:
        return False
    raise ValueError(f"Bandera booleana inválida: {value!r} (usa on/off)")


@dataclass(frozen=True, slots=True)
class Settings:
    governance_enabled: bool = False
    zero_trust_enabled: bool = False
    max_handoffs: int = DEFAULT_MAX_HANDOFFS
    hard_max_llm_calls: int = HARD_MAX_LLM_CALLS
    hard_max_usd_per_session: float = HARD_MAX_USD_PER_SESSION
    hard_max_handoffs: int = HARD_MAX_HANDOFFS
    wall_clock_s: int = WALL_CLOCK_S
    global_budget_usd: float = GLOBAL_BUDGET_USD
    project_id: str = ""
    location: str = DEFAULT_LOCATION
    model_name: str = DEFAULT_MODEL_NAME
    agent_triage_resource: str = ""
    agent_research_resource: str = ""
    agent_validator_resource: str = ""
    tools_service_url: str = ""
    dashboard_url: str = DEFAULT_DASHBOARD_URL
    spend_ledger_path: Path = Path("spend_ledger.json")
    agents_registry_path: Path = Path("deploy/agents.json")
    recordings_dir: Path = Path("recordings")

    def __post_init__(self) -> None:
        if self.max_handoffs < 1:
            raise ValueError(f"max_handoffs debe ser >= 1, recibido: {self.max_handoffs}")
        if self.hard_max_handoffs < self.max_handoffs:
            raise ValueError(
                "hard_max_handoffs debe ser >= max_handoffs "
                f"({self.hard_max_handoffs} < {self.max_handoffs})"
            )
        if self.hard_max_llm_calls < 1:
            raise ValueError(
                f"hard_max_llm_calls debe ser >= 1, recibido: {self.hard_max_llm_calls}"
            )
        if not math.isfinite(self.hard_max_usd_per_session) or self.hard_max_usd_per_session <= 0:
            raise ValueError(
                "hard_max_usd_per_session debe ser finito y > 0, "
                f"recibido: {self.hard_max_usd_per_session}"
            )
        if self.wall_clock_s < 1:
            raise ValueError(f"wall_clock_s debe ser >= 1, recibido: {self.wall_clock_s}")
        if not math.isfinite(self.global_budget_usd) or self.global_budget_usd <= 0:
            raise ValueError(
                f"global_budget_usd debe ser finito y > 0, recibido: {self.global_budget_usd}"
            )

    @property
    def worst_case_chain_usd(self) -> float:
        return self.hard_max_handoffs * self.hard_max_usd_per_session

    def model_price(self) -> ModelPrice:
        if self.model_name not in MODEL_PRICES_USD_PER_M:
            raise KeyError(
                f"Modelo sin tarifa configurada en config.py: {self.model_name!r}. "
                f"Disponibles: {sorted(MODEL_PRICES_USD_PER_M)}"
            )
        return MODEL_PRICES_USD_PER_M[self.model_name]

    @classmethod
    def from_mode(
        cls,
        mode: str,
        *,
        governance: str | bool | None = None,
        zero_trust: str | bool | None = None,
        dashboard_url: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> Settings:
        normalized_mode = mode.strip().lower()
        if normalized_mode == "vulnerable":
            default_gov, default_zt = False, False
        elif normalized_mode == "secure":
            default_gov, default_zt = True, True
        elif normalized_mode == "replay":
            default_gov, default_zt = False, False
        else:
            raise ValueError(f"Modo desconocido: {mode!r}. Usa 'vulnerable', 'secure' o 'replay'.")

        gov_override = _parse_flag(governance)
        zt_override = _parse_flag(zero_trust)
        source = os.environ if env is None else env

        return cls(
            governance_enabled=default_gov if gov_override is None else gov_override,
            zero_trust_enabled=default_zt if zt_override is None else zt_override,
            global_budget_usd=_parse_positive_float(
                source.get("GLOBAL_BUDGET_USD"), GLOBAL_BUDGET_USD, "GLOBAL_BUDGET_USD"
            ),
            project_id=source.get("GOOGLE_CLOUD_PROJECT", "").strip(),
            location=source.get("GOOGLE_CLOUD_LOCATION", DEFAULT_LOCATION).strip()
            or DEFAULT_LOCATION,
            model_name=source.get("MODEL_NAME", DEFAULT_MODEL_NAME).strip() or DEFAULT_MODEL_NAME,
            agent_triage_resource=source.get("AGENT_TRIAGE_RESOURCE", "").strip(),
            agent_research_resource=source.get("AGENT_RESEARCH_RESOURCE", "").strip(),
            agent_validator_resource=source.get("AGENT_VALIDATOR_RESOURCE", "").strip(),
            tools_service_url=source.get("TOOLS_SERVICE_URL", "").strip(),
            dashboard_url=(
                dashboard_url.strip()
                if dashboard_url
                else source.get("DASHBOARD_URL", DEFAULT_DASHBOARD_URL).strip()
                or DEFAULT_DASHBOARD_URL
            ),
        )

    @classmethod
    def from_args(cls, args: Any, *, env: Mapping[str, str] | None = None) -> Settings:
        modes: list[str] = []
        if getattr(args, "vulnerable", False):
            modes.append("vulnerable")
        if getattr(args, "secure", False):
            modes.append("secure")
        if getattr(args, "replay", None):
            modes.append("replay")

        if len(modes) != 1:
            raise ValueError(
                "Debe especificarse exactamente un modo (--vulnerable, --secure o --replay)."
            )

        return cls.from_mode(
            modes[0],
            governance=getattr(args, "governance", None),
            zero_trust=getattr(args, "zero_trust", None),
            dashboard_url=getattr(args, "dashboard_url", None),
            env=env,
        )
