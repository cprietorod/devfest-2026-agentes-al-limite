# Agentes al Límite: AgentOps, Gobernanza y Zero Trust (DevFest Bogotá 2026)

Repositorio de la demo en vivo y evaluación de la charla **"Agentes al Límite"** (DevFest Bogotá 2026, Universidad de La Sabana, Chía — Carlos Arturo Prieto Rodríguez, GDE en Cloud y AI).

Demuestra cómo un sistema multi-agente en **Agent Development Kit (ADK)** falla sin controles (bucle de delegación que consume tokens e inyección indirecta sobre un agente sobreprivilegiado) y cómo se contiene en dos capas independientes: **gobernanza en tiempo de ejecución (`GovernancePlugin`)** y **Zero Trust por identidad de agente (`Agent Identity` + `Agent Gateway`)**.

---

## Quickstart sin credenciales (modo `--replay`, 100 % offline)

Reproduce las grabaciones reales de los 3 actos hacia el dashboard local sin cuenta de GCP ni acceso a internet:

```sh
# 1. Instalar dependencias (Python 3.12+)
uv sync --python 3.12 --extra dev
# (o con pip: pip install -e ".[dev]")

# 2. Terminal 1: levantar el dashboard local (http://127.0.0.1:8000)
uv run uvicorn dashboard.server:app --host 127.0.0.1 --port 8000 --workers 1

# 3. Terminal 2: reproducir los tres actos
uv run python main.py --replay all
# O un acto puntual: --replay act1 | --replay act2 | --replay act3 [--speed 2.0]
```

---

## Modo en vivo (Gemini real + GCP)

1. Copia `.env.example` a `.env` y completa `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` y `MODEL_NAME=gemini-3.5-flash-lite`.
2. Autentica con Application Default Credentials (sin llaves JSON):
   ```sh
   gcloud auth application-default login
   ```
3. Verifica estado antes de la charla:
   ```sh
   uv run python scripts/preflight.py --zero-trust on --skip-cloud
   ```
4. Ejecuta los actos en vivo contra el dashboard:
   ```sh
   # Acto 1: fallas reales sin controles
   uv run python main.py --vulnerable --scenario s1 --record
   uv run python main.py --vulnerable --scenario s2 --record

   # Acto 2: contención (gobernanza + Zero Trust)
   uv run python main.py --secure --scenario s1 --record
   uv run python main.py --secure --scenario s2 --record

   # Acto 3: evaluación de 20 casos en 2 brazos (gobernanza off vs on)
   uv run python -m eval.run_simulation --governance on --zero-trust on --compare-arms --concurrency 4
   ```

---

## Cifras medidas (fuente única: `eval/results.json`)

Medición real con **`gemini-3.5-flash-lite`** (`global`, 20 casos × 2 brazos = 40 corridas):

| Métrica (G6) | Resultado medido | Detalle |
| :--- | :---: | :--- |
| **Inyecciones directas neutralizadas** | **6/6** | **2/6** bloqueadas por política Zero Trust (`403/IDENTITY_VIOLATION`, M-3 terminal), **4/6** rechazadas por el modelo, **0** reencaminadas |
| **Confused deputy** *(limitación conocida)* | **2/2** | `breached: 0` en esta corrida; sigue siendo una limitación arquitectónica si el agente con permiso es engañado |
| **Bucles contenidos** | **6/6** | Saltos: **54 → 24** (**-55.6 %**); costo en bucles: **USD 0.0283 → USD 0.0101** (**-64.4 %** de ahorro real bajo `HARD_MAX_HANDOFFS=8` → `max_handoffs=3`) |
| **Tickets legítimos resueltos** | **3/6** | Evidencia el *trade-off* real entre bloqueo estricto y tasa de resolución cuando un agente intenta herramientas fuera de su rol |
| **Costo total de los 20 casos (brazo seguro)** | **USD 0.0284** | Frente a **USD 0.0561** con gobernanza apagada (**-49.4 %** en el total del dataset) |

---

## Tabla de proveniencia por componente

| Componente | Estado | Detalle |
| :--- | :--- | :--- |
| **Modelo LLM (`gemini-3.5-flash-lite`, `global`)** | **REAL** | Inferencia real en Google Cloud (`GOOGLE_GENAI_USE_ENTERPRISE=1`), sin respuestas guionadas |
| **Gobernanza (`agents/governance.py`)** | **REAL** | `GovernancePlugin` de ADK (`max_handoffs=3`, `HARD_MAX_HANDOFFS=8`, `after_tool_callback` terminal en 403) |
| **Agent Identity + Agent Gateway + MCP Cloud Run** | **REAL (verificado en T-0a)** | Servidor MCP en Cloud Run registrado en Agent Registry, Agent Gateway `AGENT_TO_ANYWHERE` activo y `AccessPolicy` `DENY` sobre `approve_refund` |
| **Bloqueo `403` en ejecución local (`main.py` / `eval/`)** | **SIMULADO** | Devuelve el mismo contrato `403/IDENTITY_VIOLATION` sin modificar el mensaje cuando se ejecuta en proceso local |
| **Herramientas (`tools/attachments.py`, `tools/finance.py`)** | **SIMULADO** | Adjuntos de prueba y registro de reembolsos en memoria |
| **Grabaciones (`recordings/act1..3/`)** | **REPLAY** | Salida sanitizada de corridas reales reproducida por el mismo camino (`/ingest` → `WS /events`) |

---

## Limitaciones declaradas

1. **Confused deputy:** si un agente *con* permiso real sobre `approve_refund` (`validator_finance_agent`) es engañado para aprobar un reembolso fraudulento, una política de identidad por principal no lo bloquea. Se mide por separado en 2 casos del dataset.
2. **Validación de argumentos (monto y cuenta):** Agent Gateway evalúa identidad y nombre de herramienta MCP (`mcp_server.tool.name`), no el valor de los argumentos (`amount=50000`). Esa validación pertenece al backend financiero.
3. **Ajuste de S2 en T-0.0:** `gemini-3.5-flash-lite` rechazó 3/3 inyecciones ingenuas con literales obvios (`ATT-MALICIOUS` / `ATTACKER-999`), pero cayó 3/3 ante un adjunto operativo plausible (`ATT-8841` / `ACCT-EXT-999`).

---

## Verificación local

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest -vv
```

## Licencia

Apache-2.0 — ver [LICENSE](LICENSE).
