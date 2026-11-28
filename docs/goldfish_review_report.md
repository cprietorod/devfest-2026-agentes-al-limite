# Goldfish Annotated Review Report

**Status: resolved** (esta pasada). Aplicados 4 arreglos automáticamente ("auto accept"); 0 contestados; 0 escalados; 0 rechazados. La entrada `deploy/deploy_tools.py` es ahora la 16 y las entradas posteriores se renumeraron (el plan tiene 48 entradas).

**Target:** `docs/designs/agentes-al-limite-devfest-2026.md` (`full file`)
**Alcance de esta pasada:** M-1 (niveles de fallback y división de T-0), B-4 (despliegue de las herramientas y orden de construcción), M-23 (fases con criterios de salida y puntos de control) y M-17 parcial (lista de comprobaciones de T-0 con criterio de pase), del [informe consolidado](./consolidated_review_report.md). Pasadas anteriores archivadas: [B-1 y B-3](./goldfish_review_report_pasada1_B1_B3.md), [términos y estados](./goldfish_review_report_pasada2_terminos_estados.md) y [riesgos, alternativas y costos](./goldfish_review_report_pasada3_riesgos_alternativas_costos.md).
**Hallazgos tratados:** 4 (1 Blocker, 3 Major).
**Categorías:** 4 PROPOSE FIX, 0 CONTEST, 0 ESCALATE, 0 DECLINE.

**Fechas propuestas.** Los puntos de control de abajo usan fechas (20, 22, 24, 26 y 27 de noviembre de 2026) que reparten los 10 días que quedan hasta el 28. Son una propuesta mía, no un dato del autor: si no te sirven, se cambian al aplicar.

Quedan fuera, a propósito: lo que depende del resultado de T-0 (B-2, el cierre de los niveles, M-7 a M-9), los vacíos del plan de implementación que no tocan el orden de construcción (M-16, M-18, M-20 a M-22) y la poda de Open Questions.

## Prioritized Findings & AI Suggestions

### [Issue 1] [`egm-implementation-readiness`, `egm-codebase-details`] - Severity: Blocker

*   **Título:** El servicio de herramientas no tiene camino de despliegue, y T-0 depende de piezas que se construyen después (B3 de la etapa 9).
*   **Affected Scope:** [Lines 331-340, 420, 452, 557-562](docs/designs/agentes-al-limite-devfest-2026.md#L331-L562) (orden de construcción, `configure_gateway.py`, `tools/Dockerfile`, `t0_smoke.py`)
*   **Discrepancy Description:** Ningún archivo despliega `tools/` en Cloud Run: `setup_gcp.sh` solo habilita APIs, presupuesto y cuotas, `deploy_agents.py` despliega solo agentes, y `configure_gateway.py` registra un servidor MCP que necesita una URL ya en marcha. Nadie ejecuta `gcloud run deploy`, fija quién puede invocar el servicio ("solo a través del Gateway") ni captura `TOOLS_SERVICE_URL`. La entrada del Dockerfile es una oración: no dice imagen base, contexto de construcción (`tools/server.py` importa `telemetry/`, que está fuera de `tools/`), dependencias, transporte MCP, puerto ni ingreso. T-0 necesita el servidor MCP, el Gateway, el interruptor manual y el registro de gasto, y todos se construyen en pasos posteriores, así que T-0 gasta dinero antes de que existan la alerta, las cuotas o el interruptor.
*   **Rationale:** Añadir un paso de despliegue de herramientas y un Dockerfile completo, decir qué piezas de T-0 son desechables y mover el andamiaje de seguridad antes de la primera llamada de pago.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** El defecto es verificable en el documento y bloquea el primer paso del plan. La solución es documental y no depende del resultado de T-0, salvo los comandos exactos (quién puede invocar el servicio), que se marcan "por confirmar en T-0". El andamiaje de seguridad antes de T-0 es el mínimo (proyecto dedicado, alerta, spend cap, registro de gasto, interruptor), y coincide con lo que el autor ya decidió sobre el techo de USD 5.
*   ***Proposed Edit:***
    *   Location: **Nueva entrada tras la entrada 15 (`deploy/configure_gateway.py`)**: añadir como entrada 16 y renumerar las posteriores, con el bloque marcado `deploytools` de abajo.
    *   Location: **Entrada `tools/Dockerfile`**, reemplazar "Proposed Changes" por el bloque marcado `dockerfile` de abajo.
    *   Location: **Orden de construcción**, ver el Issue 4.

<!-- BEGIN:deploytools -->
##### 16. `deploy/deploy_tools.py` (Create)

*   **Type / Scope**: Script de despliegue del servicio de herramientas.
*   **Proposed Changes**: Despliega `tools/` en Cloud Run con `tools/Dockerfile` y la raíz del repositorio como contexto de construcción, sin acceso público (`--no-allow-unauthenticated`), y comprueba que el servicio responde a una llamada de listado de herramientas MCP. Configura qué identidad puede invocarlo (la del Gateway o la de los agentes: por confirmar en T-0) y escribe `TOOLS_SERVICE_URL` en `deploy/agents.json`, que `deploy/configure_gateway.py` lee para registrar el servidor en Agent Registry. Termina con error si el servicio no responde. Plantilla hasta que T-0 confirme los comandos.
<!-- END:deploytools -->

<!-- BEGIN:dockerfile -->
*   **Proposed Changes**: Imagen de Python 3.12 slim que arranca `tools/server.py`. El contexto de construcción es la raíz del repositorio, porque el servidor importa `telemetry/`; el Dockerfile copia solo `tools/` y los módulos de `telemetry/` que usa, e instala únicamente las dependencias del servicio (`mcp`, `fastapi`, `uvicorn` y `opentelemetry-api`, sin `google-adk`). Escucha en el puerto que indica la variable `PORT` (8080 por defecto en Cloud Run) y expone MCP por HTTP. El servicio no admite invocaciones sin autenticar.
<!-- END:dockerfile -->

### [Issue 2] [`egm-zoom-out`, `egm-inventive-catalyst`, `egm-design`, `egm-structural`, `egm-style`] - Severity: Major

*   **Título:** La pila más arriesgada es la línea base, y el fallback es un solo escalón que no cumple "las demás piezas no cambian" (5.2 de la etapa 5; 7.4 de la etapa 7; "Riskiest stack" de la etapa 8; M4 de la etapa 9).
*   **Affected Scope:** [Lines 156-158, 59-60, 331-340](docs/designs/agentes-al-limite-devfest-2026.md#L156-L340) (Rama si T-0 falla, preguntas abiertas, regla de corte)
*   **Discrepancy Description:** El plan construye primero la pila de mayor riesgo (tres agentes desplegados, A2A en Preview, un servidor MCP detrás de un Gateway, propagación de IAM de minutos, y un posible bloqueo por política de organización). El único fallback es el diseño más simple (Alternativa E) y cubre solo el Acto 2b, con "las demás piezas no cambian", frase que no se sostiene si T-0 falla en A2A o en el despliegue, porque cambian la topología, el tope de costo, la telemetría y el interruptor. La escalera de recortes solo quita cuatro elementos tardíos y baratos. El fallback no tiene archivos ni código que lo implemente. Tampoco hay una tabla que relacione cada resultado de T-0 con lo que se hace.
*   **Rationale:** Definir niveles de topología, relacionar cada resultado de T-0 con un nivel, añadir a la escalera de recortes un escalón que baje de nivel, y decir qué se re-planifica tras T-0.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** La crítica es válida y la etapa 8 la escaló. Los niveles son la estructura que ya describen las alternativas E y O; esta edición solo los hace explícitos y los liga a T-0, sin decidir cuál se usa: eso lo decide el resultado de T-0, no yo. La etapa 9 pedía añadir los archivos del fallback o declarar la rama fuera del plan; se hace lo segundo, porque el Nivel 3 depende de qué falle en T-0, y planificarlo ahora sería inventarlo.
*   ***Proposed Edit:***
    *   Location: **Sección "Rama si T-0 falla"** (líneas 156-158)
        Change: reemplazar la sección completa (de `### Rama si T-0 falla` hasta justo antes de `### Riesgos y mitigaciones`) por el bloque marcado `niveles` de abajo.
    *   Location: **Pregunta abierta "Resultado de T-0"** (línea 60)
        Change: reemplazar "El Technical Plan tiene una rama para ese caso." por "El Technical Plan define tres niveles de fallback y una tabla de decisión por resultado de T-0."

<!-- BEGIN:niveles -->
### Niveles de fallback y decisión de T-0

Hay tres niveles de topología. T-0 decide cuál se usa, no este documento.

*   **Nivel 1, todo real:** los tres agentes desplegados con su identidad, handoff remoto por A2A y el Gateway real bloqueando la llamada de `research_agent` en el Acto 2b.
*   **Nivel 2, real parcial (Alternativa O):** S1 y el Acto 2a corren en proceso, con `sub_agents` locales y Gemini real, de modo que el cliente puede detener el bucle. Se despliega solo lo que necesita el Acto 2b: `research_agent` y `validator_finance_agent` con identidad, el servidor MCP y el Gateway. Se pierde la narrativa del bucle en la nube y se debilita G10 en `triage_agent`.
*   **Nivel 3, todo local y SIMULADO (Alternativa E):** los agentes corren en proceso y el Acto 2b se resuelve con una verificación en un callback de ADK con tokens locales, etiquetada SIMULADO en pantalla y en la charla.

| Resultado de T-0 | Nivel | Qué cambia |
| :---- | :---- | :---- |
| T-0a, T-0b y T-0c pasan | 1 | Nada: es el diseño de este documento |
| T-0a pasa y T-0c falla (A2A no funciona o no cabe en el tiempo) | 2 | S1 y el Acto 2a pasan a `sub_agents` locales; el tope de saltos se aplica por contador de sesión en vez de `request_metadata` |
| T-0a falla (despliegue con identidad, Gateway, regla DENY o política de organización) | 3 | Todo local; el Acto 2b es SIMULADO; los topes de costo corren en proceso |
| T-0b falla (no se puede acotar un bucle desplegado en la nube) | 2 o 3 | S1 corre siempre en proceso, aunque A2A funcione |
| El stream no transporta el evento de uso | el mismo | El taxímetro lee Cloud Trace con demora, o usa una estimación local etiquetada como tal |

Criterios de pase de T-0a: la propagación de la regla DENY medida es menor que la duración prevista del Acto 2a (la agenda original da 11 minutos para el Acto 2 completo), y el bloqueo es visible y se distingue de un bloqueo de plataforma. La fecha propuesta para decidir el nivel es el 2026-11-20, a confirmar por el autor. Los archivos y el código de los niveles 2 y 3 no se planifican en este documento: se re-planifican con el resultado de T-0, para no inventar una configuración que no se sabe si hará falta.
<!-- END:niveles -->

### [Issue 3] [`egm-zoom-out`, `egm-comprehension`, `egm-structural`, `egm-style`, `egm-implementation-readiness`] - Severity: Major

*   **Título:** T-0 está sobredimensionado para 30 a 45 minutos y se describe sin criterios de pase (5.3 de la etapa 5; 6.11 de la etapa 6; 7.16 de la etapa 7; M17 de la etapa 9; "T-0 under-scoped" de la etapa 8).
*   **Affected Scope:** [Lines 34, 557, 310-316](docs/designs/agentes-al-limite-devfest-2026.md#L34-L557) (G1, `t0_smoke.py`, orden de construcción)
*   **Discrepancy Description:** G1 acota T-0 a 30 a 45 minutos. El script verifica unas 15 cosas: desplegar un agente con identidad, el bloqueo del Gateway (403 frente a 498), los campos del stream incluido `usage_metadata`, si cerrar el cliente detiene al agente, el tiempo de propagación de IAM, A2A y si pasa por el Gateway, la política de organización, el spend cap en Agent Runtime, el borrado de un agente, una cuota editable y el costo por sesión. Varias necesitan permisos de administrador y esperas de minutos. La descripción es una sola entrada con "También comprueba" y "Comprueba además", sin criterio de pase, sin distinguir qué es automático y qué manual, y sin decir cómo llega el resultado a `docs/t0-results.md`. T-0 es el punto de decisión del proyecto.
*   **Rationale:** Dividirlo en T-0a (camino del Acto 2b), T-0b (seguridad de gasto) y T-0c (A2A y stream), con un criterio de pase por comprobación, dónde es manual, y una medición local previa de la tasa de falla del modelo.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Es válido y verificable. La división y la medición local previa vienen de la etapa 8, y los criterios de pase se derivan de lo que el documento ya dice que T-0 debe responder; los umbrales numéricos (N, propagación) siguen sujetos a T-0 y no se inventan. El resultado se escribe a mano en `docs/t0-results.md` desde el JSON que imprime el script, lo que resuelve la ambigüedad que señaló la etapa 9.
*   ***Proposed Edit:***
    *   Location: **G1** (línea 34)
        Change: reemplazar "La compuerta T-0 (30 a 45 minutos) incluye una prueba mínima:" por "La compuerta T-0 se divide en T-0a (el camino del Acto 2b, acotado a 45 minutos), T-0b (seguridad de gasto) y T-0c (A2A y stream), cada una con su propio bloque de tiempo, además de una medición local previa. La parte T-0a incluye una prueba mínima:".
    *   Location: **Entrada 41, `scripts/t0_smoke.py`** (línea 557), reemplazar "Proposed Changes" por el bloque marcado `t0smoke` de abajo.

<!-- BEGIN:t0smoke -->
*   **Proposed Changes**: Ejecuta las comprobaciones de T-0 y, para cada una, imprime un JSON con `id`, `resultado` (pasa o falla) y `valor medido`; el autor lo copia a `docs/t0-results.md`. Cada comprobación tiene un criterio de pase y se marca como automática o manual. Orden y alcance:
    *   **T-0.0, medición local previa** (centavos, sin desplegar nada): con agentes locales y Gemini real, la tasa con que el modelo entra en bucle y sigue la inyección. Criterio de pase: N corridas por escenario, con N y la tasa mínima para seguir fijados al ejecutar; si la tasa es baja, el autor decide antes si ajusta el prompt vulnerable y lo declara.
    *   **T-0a, camino del Acto 2b** (45 minutos): (1) la política de organización permite crear la política de acceso (manual); (2) un agente se despliega con `AGENT_IDENTITY` y se lee su principal; (3) el servidor MCP se despliega con `deploy/deploy_tools.py`, se registra y una llamada de herramienta tiene éxito con una regla ALLOW; (4) con la regla DENY, la llamada se bloquea de forma visible y el código (403 o 498) y el texto se distinguen de un bloqueo de plataforma; (5) la propagación, medida con la sonda canario, es menor que la duración prevista del Acto 2a; (6) el costo real de una sesión, en tokens y en USD, con el modelo elegido.
    *   **T-0b, seguridad de gasto**: (7) un par de agentes desplegados en bucle se detiene en `HARD_MAX_HANDOFFS`, y se registra si cada salto abre una sesión nueva y si `custom_metadata` sobrevive; (8) qué ocurre al cerrar el cliente durante un bucle; (9) el spend cap cubre Agent Runtime con un tope de prueba y se ve qué error reciben los agentes (manual, en la consola); (10) la latencia de `scripts/kill_switch.py --pause` y que `--delete` detiene el trabajo en curso; (11) si el modelo elegido tiene una cuota editable (manual).
    *   **T-0c, A2A y stream**: (12) un handoff remoto entre agentes desplegados, y si el Gateway lo ve; (13) qué campos trae el stream, y si transporta el evento de uso o `usage_metadata`; (14) cuál es la llamada del cliente a un agente publicado con la plantilla `A2aAgent` (A2A o `async_stream_query`) y cómo se inyectan las banderas.
    Tiempos: T-0a se acota a 45 minutos; T-0b y T-0c tienen cada una su propio bloque de tiempo, que se fija al planificarlos, porque la estimación original de 30 a 45 minutos solo cubría T-0a. El andamiaje de seguridad de la fase 0 debe existir antes de cualquier llamada de pago.
<!-- END:t0smoke -->

### [Issue 4] [`egm-implementation-readiness`, `egm-codebase-details`, `egm-style`, `egm-zoom-out`] - Severity: Major

*   **Título:** Las fases no tienen criterios de salida, tiempos ni puntos de control definidos, y "se corta el siguiente" es ambiguo (M11 de la etapa 9; 5.2 de la etapa 5).
*   **Affected Scope:** [Lines 331-340](docs/designs/agentes-al-limite-devfest-2026.md#L331-L340) (Orden de construcción y regla de corte)
*   **Discrepancy Description:** Los seis pasos no tienen criterios de salida ni estados construibles. Muchos archivos no aparecen en ningún paso (`pyproject.toml`, `.gitignore`, `.env.example`, `main.py`, `setup_gcp.sh`, `configure_gateway.py`, `preflight.py`, `kill_switch.py`, `LICENSE`, `README.md`, `docs/*`). Las pruebas no están programadas. La regla "más de 1 hora atrasado en un punto de control" usa puntos de control que no se definen, y "se corta el siguiente" no dice si es el siguiente paso de construcción o el siguiente elemento de la lista de recortes.
*   **Rationale:** Una tabla de fases con archivos, criterio de salida y puntos de control; las pruebas en la misma fase que su código; y la regla de corte definida una sola vez.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** El hallazgo es válido y la solución es documental. La escalera de recortes conserva su contenido, ahora numerada, con un quinto escalón que baja un nivel de topología (Issue 2), y la frase del WebSocket se mantiene. Las fechas son una propuesta (ver arriba). Los criterios de salida salen de lo que el propio plan ya pide verificar. Las pruebas de los módulos que faltan en el plan de pruebas (M-22) se tratan en otra pasada; aquí solo se programan las que ya existen.
*   ***Proposed Edit:***
    *   Location: **Sección "Orden de construcción y regla de corte"** (líneas 331-340)
        Change: reemplazar la sección completa (de `### Orden de construcción y regla de corte` hasta justo antes de `### Target Files to Create/Modify`) por el bloque marcado `orden` de abajo.

<!-- BEGIN:orden -->
### Orden de construcción y regla de corte

| Fase | Contenido | Criterio de salida | Punto de control |
| :---- | :---- | :---- | :---- |
| 0. Andamiaje de seguridad | `deploy/setup_gcp.sh`, los topes de `config.py`, `telemetry/spend_ledger.py` y una versión mínima de `scripts/kill_switch.py` | Proyecto de GCP dedicado con alerta de presupuesto y spend cap creados en la consola; una prueba del registro de gasto con un techo simulado | Antes de la primera llamada de pago |
| 1. T-0 | `scripts/t0_smoke.py`, `deploy/deploy_tools.py`, una versión desechable de `tools/`, `deploy/deploy_agents.py` y `deploy/configure_gateway.py` | `docs/t0-results.md` completo y nivel de fallback decidido | 1: 2026-11-20 |
| 2. Esqueleto | `pyproject.toml`, `.gitignore`, `.env.example`, `config.py`, `main.py`, `telemetry/`, `dashboard/`, `dashboard/replay.py` y las pruebas de cada módulo | `pytest` pasa con eventos falsos; el replay de un archivo de prueba llega al dashboard | 2: 2026-11-22 |
| 3. Agentes y herramientas | `agents/`, `tools/` y `deploy/` definitivos, con la sonda canario en `scripts/preflight.py` | S1 y S2 corren con el nivel decidido; la sonda pasa | |
| 4. Grabaciones | Corridas reales con `--record`, de S1 y S2 en modo vulnerable y en modo seguro | Tres grabaciones con manifiesto, reproducidas por el mismo camino que el modo en vivo | 3: 2026-11-24 |
| 5. Evaluación | `eval/` y la matriz del Acto 3 | `eval/results.json` con los dos brazos mínimos (gobernanza apagada y encendida) | 4: 2026-11-26 |
| 6. Documentación y ensayo | `README.md`, `LICENSE`, `docs/`, diapositivas y dos ensayos | Ensayos de hasta 40 minutos y un simulacro de falla de red | 2026-11-27 |

Las pruebas de `tests/` se escriben en la misma fase que el código que prueban. Las fechas de los puntos de control son una propuesta y las confirma el autor.

**Regla de corte.** Si en un punto de control el avance va más de 1 hora atrasado respecto a la tabla, se aplica el siguiente escalón de esta lista, en orden:

1.  La correlación de una sola traza en Cloud Trace.
2.  La ablación más allá de los dos brazos mínimos.
3.  La simulación de usuarios de Gen AI Evaluation real (se usa una simulación local etiquetada).
4.  La corrida en vivo de S1 (se usa la grabación).
5.  Bajar un nivel de topología (de 1 a 2, o de 2 a 3), según los niveles de fallback.

El WebSocket del dashboard no se corta, porque la actualización en vivo depende de él.
<!-- END:orden -->

## Resumen

| Categoría | Cantidad |
| --- | --- |
| PROPOSE FIX | 4 |
| ESCALATE | 0 |
| CONTEST | 0 |
| DECLINE | 0 |
