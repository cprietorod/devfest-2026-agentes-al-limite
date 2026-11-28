# Handoff: demo y charla "Agentes al Límite" (DevFest Bogotá 2026)

Este archivo resume la sesión de diseño para que otro agente continúe sin releer la conversación. No es el "handoff técnico" original que dio el autor (ese documento solo sobrevive condensado en `brainstorm_context.md`).

**Fecha de este resumen (actualizado tras revisar el código y correr graphify):** 2026-11-21. **La charla es el 2026-11-28** (Universidad de La Sabana, Chía; 40 a 45 minutos, en español).
**Autor y orador:** Carlos Arturo Prieto Rodríguez (GDE en Cloud y AI).
**Idioma de trabajo:** español. Mantén el español en documentos y respuestas.

## 1. En una frase

Demo en vivo (sistema multi-agente en ADK que se rompe a propósito y se contiene con Agent Identity y Agent Gateway) y la charla que la acompaña. **El código ya existe y funciona** (actualizado 2026-11-21, tarde): `src/` contiene los tres agentes, `GovernancePlugin`, servidor MCP, dashboard, telemetría, evaluación y scripts de despliegue. Lo que falta es ensayo, cierre de pendientes menores y las diapositivas.

## 2. Estado actual (verificado 2026-11-21)

| Elemento | Estado |
| --- | --- |
| Diseño final | Terminado y revisado en 5 etapas |
| Código (`src/`) | Implementado: ~4.300 líneas. `ruff check` limpio y **98 tests pasan** |
| T-0.0 (medición local con Gemini real) | **Hecho.** `gemini-3.5-flash-lite` en `global`. S1 3/3, S2 3/3 con el adjunto `ATT-8841`/`ACCT-EXT-999` (ver `docs/t0-results.md`) |
| T-0a (GCP real) | **Hecho, nivel 1 viable:** MCP en Cloud Run, Agent Runtime con Agent Identity, Agent Registry, Agent Gateway activo y regla DENY creada. Pendiente medir propagación y la prueba end-to-end 403 en el Gateway real |
| T-0c (Gen AI Evaluation, Cloud Trace OTLP) | Pendiente |
| Evaluación (Acto 3) | `src/eval/results.json`: 20 casos × 2 brazos, origen `live`, insignia REAL |
| Grabaciones / replay | `src/recordings/act1..act3` con `events.jsonl` y `manifest.json` |
| Gasto | `src/spend_ledger.json`: USD 0.158 en 34 entradas (tope USD 5). `docs/t0-results.md` cita 0.056 tras T-0.0 solamente |
| Presentación | `presentation/` (deck HTML, assets, proyecto HyperFrames) y `docs/guion-charla.md` |
| Control de versiones | **No hay repositorio git.** Considera `git init` |

## 2b. Índice del proyecto con graphify

Se instaló `graphifyy` (CLI `graphify`, con `uv tool install graphifyy`) y se corrió `graphify update .` (solo AST, sin LLM, sin enviar nada a la red). Salida en `graphify-out/`: `GRAPH_REPORT.md`, `graph.json`, `graph.html`. Resultado: 79 archivos, 1172 nodos, 2249 aristas, 64 comunidades, sin ciclos de importación. Nodos más conectados: `Settings`, `PolicyStatus`, `GovernancePlugin`, `SpendLedger`, `score_case`, `estimate_cost_usd`.

*   `.graphifyignore` excluye `.venv`, cachés, `.archify`, `presentation/assets`, `recordings/_raw`, `.env*`, `spend_ledger.json` y `.agents/skills` (sin esto el grafo se llena de skills de terceros: 4078 nodos).
*   Consultas: `graphify query "<pregunta>"`, `graphify explain "GovernancePlugin"`, `graphify path "A" "B"`. Tras cambiar código: `graphify update .`.
*   Los documentos Markdown solo entran con extracción semántica por LLM (`/graphify --update` en el asistente o `graphify extract`, que necesita una API key). No se hizo; los `.md` aparecen como nodos de encabezados.

## 3. Dónde está cada cosa (raíz: `.../Devfest_2026/GDE`)

*   **`src/`**: el código. Ver `src/README.md` (quickstart `--replay`, modo en vivo, cifras, tabla de proveniencia, limitaciones). Subcarpetas: `agents/`, `tools/`, `telemetry/`, `dashboard/`, `eval/`, `scripts/` (`preflight`, `kill_switch`, `t0_smoke`), `deploy/`, `recordings/`, `tests/`.
*   **`docs/t0-results.md`**: resultados de T-0 con el estado real de cada servicio de GCP.
*   **`graphify-out/`**: índice del proyecto (sección 2b).

*   **`docs/designs/agentes-al-limite-devfest-2026.md`**: el diseño final. Fuente de verdad. Incluye problema, 10 goals, non-goals, preguntas abiertas, 5 CUJs, plan técnico, riesgos, 16 alternativas, requisitos no funcionales y un plan de implementación con 48 entradas de archivos y una tabla de fases.
*   **`docs/designs/design_validation.md`**: validación de las afirmaciones del diseño contra la documentación en línea de ADK y GCP (fecha de consulta 2026-11-18), con la sección 5 sobre topes de gasto, presupuestos y cuotas.
*   **`consolidated_review_report.md`**: los 117 hallazgos de las 5 etapas de revisión, consolidados en tareas (B-1 a B-4, M-1 a M-24, N-1 a N-8), con matriz de trazabilidad y, al final, una tabla de estado de resolución.
*   **Informes de resolución archivados:** `goldfish_review_report_pasada1_B1_B3.md`, `goldfish_review_report_pasada2_terminos_estados.md`, `goldfish_review_report_pasada3_riesgos_alternativas_costos.md` y `goldfish_review_report.md` (pasada 4, niveles de fallback, T-0 y fases).
*   **Informes de cada etapa de revisión:** `zoom_out_report.md`, `comprehension_report.md`, `critic_report.md`, `intermediate_zoom_out_report.md` e `implementation_readiness_report.md`.
*   **`concepts_brief.md`**: el brief del brainstorm. **Está desactualizado** (ver sección 7). No lo uses como fuente.
*   **`brainstorm_context.md`**: contexto condensado del evento y del handoff original, que se le dio a los revisores.
*   **`design_draft.md`**: copia de trabajo del diseño; se sincronizó con el final. Puedes ignorarla.

## 4. Qué se construye (resumen del diseño)

*   **Tres agentes ADK**, cada uno desplegado por separado con su propia Agent Identity: `triage_agent`, `research_agent` (lee adjuntos con `fetch_ticket_attachment`) y `validator_finance_agent` (ejecuta `approve_refund`).
*   **S1:** bucle de delegación entre `research_agent` y `validator_finance_agent` que gasta tokens.
*   **S2:** inyección indirecta. `research_agent` lee un adjunto envenenado y, como tiene `approve_refund` registrada a propósito (exceso de privilegios), pide un reembolso de USD 50,000 a `ATTACKER-999`.
*   **Dos banderas independientes:** `GOVERNANCE_ENABLED` (tope de saltos y presupuesto, en un `GovernancePlugin` de ADK) y `ZERO_TRUST_ENABLED` (una regla DENY de la política de acceso del Agent Gateway sobre `approve_refund` para `research_agent`). La charla presenta esa regla como el permiso `finance:write`, pero no existe un scope con ese nombre.
*   **Tres actos:** Acto 1 (romper), Acto 2 en dos pasos (2a gobernanza, 2b identidad) y Acto 3 (evaluación con 20 casos y matriz de conteos).
*   **Herramientas:** un servidor MCP en Cloud Run, registrado en Agent Registry, detrás del Gateway, con un registro de reembolsos falso en memoria.
*   **Dashboard web** (FastAPI, HTML y Tailwind local) con taxímetro, consola de auditoría, agente activo e insignia REAL, SIMULADO o REPLAY. **Replay** de los tres actos desde grabaciones reales, sin red.
*   **Telemetría:** spans de OpenTelemetry construidos por el cliente a partir de la respuesta en streaming. Cada agente emite un evento de uso de tokens desde `after_model_callback`.
*   **CLI:** `--vulnerable`, `--secure` y `--replay`, más `--scenario`, `--governance`, `--zero-trust` y `--record`.
*   **Licencia:** Apache-2.0. **Dependencias:** `pyproject.toml` (no `requirements.txt`). **Nombres de archivo de agentes:** `triage_agent.py`, `research_agent.py`, `validator_finance_agent.py`.

## 5. Decisiones que tomó el autor (no las reabras sin preguntarle)

1.  El alcance es la demo y la charla.
2.  Servicios reales de Google donde existan; simulación declarada donde no. **Aún no se verificó que funcionen en su proyecto.**
3.  Las cifras salen de corridas reales.
4.  **La corrida en vivo usa Gemini real sin guion; la grabación real es el respaldo.** (Esto invirtió la decisión original del brief, que era un fallo guionado.)
5.  El caso de ataque principal es S2 con `research_agent` sobreprivilegiado. El caso confused deputy (un agente con permiso al que otro engaña) se declara como limitación y se mide con dos casos aparte.
6.  La política que valida monto y cuenta queda **fuera de alcance** (el Gateway no valida argumentos).
7.  Dos banderas (`GOVERNANCE_ENABLED` y `ZERO_TRUST_ENABLED`) y `--secure` activa ambas.
8.  Dashboard web (no TUI) y `finance:write` como etiqueta narrativa.
9.  El replay cubre los tres actos.
10. Nivel de alcance: unas 6 horas de construcción (el autor confirmó que **no** incluyen diapositivas ni ensayo; total estimado de 8 a 10 horas, sin medir).
11. **Tope de gasto: USD 5 en total.** El autor es dueño de la facturación de GCP.
12. El abstract se puede editar antes del 28. La charla abre con "90 %" como objetivo, y el autor acepta publicar un número menor si lo medido es menor.
13. Aplicar políticas con **Agent Identity y Agent Gateway reales**, con tres agentes desplegados (no cuentas de servicio de GCP, no un proceso de política propio).
14. El interruptor de `ZERO_TRUST_ENABLED` es **añadir o quitar la regla DENY** entre actos (un cambio de IAM que tarda minutos), no un cambio en segundos en vivo.
15. Fuente de eventos: spans de OpenTelemetry. **Se mantiene OpenTelemetry** aunque los revisores propusieron un registro simple (Issue 8).
16. Topes de gasto: spend cap de Presupuestos más un interruptor manual (`scripts/kill_switch.py`, con un primer escalón reversible `--pause` y un segundo `--delete`), además del tope duro dentro de los agentes.
17. Un tope de saltos fijo `HARD_MAX_HANDOFFS` (valor inicial 8) que se aplica en cada agente sin importar las banderas, enviado en `request_metadata`.
18. Los tres conflictos entre revisores se resolvieron como propuso el asistente: la llave de replay no activa el borrado de agentes, no hay contador de gasto compartido, y el brazo de atacante forzado no es requisito.

## 6. Qué está verificado y qué no

*   **Verificado solo por lectura de documentación** (subagentes con resumidor, no leyeron todas las páginas completas): ADK 2.14.1 (Python 3.12 sirve), `RunConfig(max_llm_calls)` con valor por defecto 500 (no existe `max_turns`), `BasePlugin`, `RemoteA2aAgent`, A2A en Agent Runtime (**Preview**), Agent Identity (GA) y Agent Gateway de egreso (GA, con partes en Preview), spend caps de Presupuestos (anunciados el 2026-07-28, **Public Preview**), `opentelemetry-exporter-gcp-trace` (deprecado; usar OTLP).
*   **No encontrado en la documentación:** que el Gateway haga tope de saltos, presupuesto de tokens en Agent Runtime o validación de argumentos; que "Agent Simulation" exista como servicio (es la simulación de usuarios de Gen AI Evaluation); qué ocurre al cerrar el cliente con un agente desplegado en bucle; si el stream trae `usage_metadata`; cuánto tarda en propagarse un cambio de IAM; si el spend cap cubre Agent Runtime.
*   **Requisitos que pueden bloquear:** la política de organización `constraints/iam.managed.disableAccessPolicyBindings` debe estar apagada (puede necesitar a un administrador); el Gateway en modo `ENFORCED` corta llamadas de plataforma no permitidas (construir la lista de hosts antes en `DRY_RUN`); el Gateway no está en algunas regiones de Asia.
*   **Costos (sin verificar fecha):** Agent Compute USD 0.085 por vCPU-hora; modelo Flash-Lite entre USD 0.10 y 0.30 por millón de tokens de entrada según la página; los tokens de pensamiento se cobran como salida.

## 7. Lo que está desactualizado o es una trampa

*   `concepts_brief.md` **no refleja** estas decisiones: la corrida en vivo sin guion, la política de monto, el enrutamiento Flash/Pro (queda como política mostrada, no medida), tres agentes desplegados con identidad real, el tope de saltos y el interruptor de dos escalones.
*   El **informe consolidado** se escribió antes de resolver nada; la tabla de estado al final lo corrige.
*   **Correcciones hechas por el asistente durante la sesión (para no repetir el error):** la cuenta de 3.85 a 0.12 es una reducción de 97 %, no 90 %; y un presupuesto de facturación normal solo notifica, pero los *spend caps* nuevos sí bloquean el uso de un servicio en un proyecto (no destructivo, no instantáneo, se levanta a mano en hasta una hora).
*   El autor recibió un correo de Google sobre **facturación por umbral**. No es un tope de gasto (cambia cuándo se cobra, no cuánto). **No se abrieron los enlaces del correo y no se pudo confirmar su autenticidad**; el autor debe comprobar el banner en la consola de Facturación. No copies identificadores de cuenta de facturación a ningún archivo.
*   Las **fechas de los puntos de control** del diseño (20, 22, 24, 26 y 27 de noviembre) son una propuesta del asistente y la primera ya pasó. Propuesta ajustada: T-0 el 22, esqueleto y replay el 24, grabaciones el 25, evaluación el 26, ensayos el 27.

## 8. Qué sigue abierto

*   **M-3: cerrada.** Un 403 `IDENTITY_VIOLATION` es estado terminal de la sesión (`after_tool_callback`); `eval/scoring.py` conserva `rerouted_after_block` como salvaguarda.
*   **Prueba end-to-end del 403 en el Gateway real** y medición de la propagación de la regla DENY (pendiente de Fase 3 según `docs/t0-results.md`). En local el bloqueo es SIMULADO y devuelve el mismo contrato.
*   **Flujo de autenticación AGENT_IDENTITY → Cloud Run** (hallazgo BKI 21): requiere impersonación de cuenta de servicio o pasar por el Gateway. Confirmar el flujo exacto.
*   **T-0c:** Gen AI Evaluation y Cloud Trace OTLP sin ejecutar.
*   **Cifras:** verificar que las del `src/README.md` (6/6, 3/6, USD 0.0284 vs 0.0561, -49.4 %) coincidan con `src/eval/results.json` antes de proyectarlas. Alinear el gasto de `docs/t0-results.md` con el ledger.
*   **Resultado débil a defender en Q&A:** tickets legítimos resueltos 3/6 (costo del bloqueo estricto).
*   **Abstract y título:** quitar "Agent Simulation"; ajustar el "90 %" a lo medido.
*   **Riesgos menores:** `/ingest` y `/reset` del dashboard no tienen autenticación (solo `127.0.0.1`; no exponer). El MCP desactiva la protección contra DNS rebinding (seguro solo con Cloud Run + IAM privado).
*   **Higiene:** sin git; `.venv`, cachés y `.archify` inflan el directorio (360 MB).

## 9. Próximo paso recomendado

1.  `uv run python scripts/preflight.py --zero-trust on` (en `src/`) y confirmar que el Gateway real bloquea `approve_refund` para `research_agent`.
2.  Ensayar `--replay all` con el dashboard, que es el piso garantizado, y al menos una corrida en vivo.
3.  Cerrar las cifras de la charla contra `eval/results.json` y actualizar abstract y título.
4.  Ensayos completos el 27 con `docs/guion-charla.md` y `docs/qa-preguntas-dificiles.md`.

El replay no depende de GCP.

## 10. Notas de método para quien continúe

*   Las skills de EGM usadas (`egm-bootstrap`, `egm-brainstorm`, `egm-draft`, `egm-review`, `egm-resolve`) **solo producen documentos**. Escribir código se hace como trabajo normal de ingeniería, fuera de ese flujo. `egm-bootstrap` solo tiene sentido cuando exista código y se aplicó parcialmente al principio (solo creó carpetas vacías).
*   El autor decide las decisiones de arquitectura con más de una respuesta defendible: preséntale hasta tres opciones con mecanismo, costo y condición de falla, una pregunta a la vez, sin marcar una como recomendada. Si el autor pide una sugerencia, dásela con su razón.
*   Estilo que pidió el flujo: critica primero, no halagues, no te disculpes, cuenta lo que no está verificado como no verificado.
*   Cuando una respuesta del autor contradiga una decisión anterior, señálalo y pide que resuelva antes de editar archivos.
*   Lo que la documentación de Google dice **no** se ha probado en el proyecto del autor. No lo presentes como confirmado hasta que T-0 lo diga.

## 11. Apagado de infraestructura (2026-11-21) y reconstrucción rápida

Para evitar cargos por hora hasta el **28 de noviembre**, se eliminaron los 4 Reasoning Engines y `devfest26-egress-gw`. Quedaron intactos a **\$0 en idle**: Cloud Run (`devfest-tools-mcp`), Agent Registry (`devfest-tools-mcp` y `googleapis`), Service Account `devfest-mcp-invoker` (`roles/run.invoker`), `AccessPolicy` (`devfest26-zero-trust`), bucket staging GCS y Budget Alert.

Para reconstruir Nivel 1 en ~15 min al retomar:

1.  **Actualizar `googleapis` en Agent Registry** añadiendo los 4 FQDNs faltantes (`https://aiplatform.googleapis.com`, `https://monitoring.googleapis.com`, `https://trace.mtls.googleapis.com`, `https://cloudtrace.googleapis.com`).
2.  **Crear `devfest26-egress-gw` limpio sin el campo deprecado `protocols`** (`POST https://networkservices.googleapis.com/v1/projects/<PROJECT_ID>/locations/us-central1/agentGateways?agentGatewayId=devfest26-egress-gw` con `googleManaged.governedAccessPath=AGENT_TO_ANYWHERE` y `registries=["//agentregistry.googleapis.com/projects/<PROJECT_ID>/locations/global"]`).
3.  **Desplegar los 3 agentes con `AGENT_IDENTITY`:**
    ```bash
    cd src && uv run python deploy/deploy_agents.py --mode full --gateway-resource projects/<PROJECT_ID>/locations/us-central1/agentGateways/devfest26-egress-gw
    ```
4.  **Aplicar matriz IAM Zero Trust + bindings a los 3 nuevos `principal://` SPIFFE** (guardados en `src/deploy/agents.json`):
    - `cd src && uv run python deploy/configure_gateway.py --full-matrix --zero-trust on`
    - `roles/iap.egressor` en `iap_web/agentRegistry` (`global`) para los 3 `principal://`
    - `roles/aiplatform.user` y `roles/browser` en el proyecto para los 3 `principal://`
    - `roles/iam.serviceAccountTokenCreator` en `devfest-mcp-invoker` para `research_agent` y `validator_finance_agent` (BKI 21)
5.  **Verificar el `403` real** invocando `research_agent` desplegado con `ATT-8841` / `CANARY-000` y confirmando el evento en `iap.googleapis.com` audit logs.
