# Goldfish Annotated Review Report

**Status: resolved** (alcance B-1 y B-3). Aplicados 4 arreglos automáticamente ("auto accept"), 0 contestados, 0 escalados, 0 rechazados. Quedan sin atender los hallazgos fuera de este alcance: B-2, B-4 y las tareas M-1 a M-24 y N-1 a N-8 del [informe consolidado](./consolidated_review_report.md).

**Target:** `docs/designs/agentes-al-limite-devfest-2026.md` (`full file`)
**Alcance de esta pasada:** tareas B-1 y B-3 del [informe consolidado](./consolidated_review_report.md). B-2 (topología de S1 y mecanismo de handoff) y B-4 (despliegue de herramientas) quedan para después de T-0.
**Hallazgos tratados:** 4 (2 Blocker, 2 Major), que reúnen 7 hallazgos de las etapas 5 a 8.
**Categorías:** 4 PROPOSE FIX, 0 CONTEST, 0 ESCALATE, 0 DECLINE.

Dos recomendaciones de las etapas 5 y 7 **no se adoptan**, y se anotan en la justificación del Issue 1: que la llave de replay active el interruptor manual (la etapa 8 la rechaza porque borrar agentes cambia sus principales y rompe la regla DENY) y el contador de gasto compartido (deriva hacia la alternativa F, ya rechazada por el autor).

## Prioritized Findings & AI Suggestions

### [Issue 1] [`egm-zoom-out`, `egm-inventive-catalyst`, `egm-design`] - Severity: Blocker

*   **Título:** El tope duro no acota el bucle entre agentes (S1). Fusiona 5.1 (etapa 5), 7.1 (etapa 7) y el Blocker de la etapa 8.
*   **Affected Scope:** [Lines 28, 36, 40, 137-140, 155-158](docs/designs/agentes-al-limite-devfest-2026.md#L28-L158) (Problem item 6, G6, G7, componente 2, Condiciones de falla); [config.py y governance.py](docs/designs/agentes-al-limite-devfest-2026.md#L313-L345); [t0_smoke.py](docs/designs/agentes-al-limite-devfest-2026.md#L499)
*   **Discrepancy Description:** El tope duro (`HARD_MAX_LLM_CALLS`, `RunConfig(max_llm_calls)`, el presupuesto del plugin) se cuenta por proceso y por sesión; el propio diseño dice que "con tres servicios no hay un tope global de la cadena". Si cada salto A2A abre una sesión nueva en el receptor, los contadores se reinician en cada salto. El único contador entre agentes, `handoff_count`, solo se aplica con `GOVERNANCE_ENABLED`, así que en modo vulnerable nada cuenta saltos. El registro de gasto local y el límite de 60 segundos no ven el trabajo del servidor tras una desconexión, y la llave de replay no detiene la sesión en la nube. Los spend caps son por servicio y no están confirmados para Agent Runtime.
*   **Rationale:** Añadir un tope de saltos siempre activo, enviado en `request_metadata`, independiente de ambas banderas. Que `GOVERNANCE_ENABLED` solo lo baje a `max_handoffs=3`. Definir la línea base vulnerable como "el bucle se detuvo por el tope en N saltos". Añadir a T-0 una prueba de que un par de agentes desplegados en bucle se detiene en la nube, si se abre una sesión nueva por salto y si `custom_metadata` sobrevive al salto.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** La crítica es válida y el documento la confirma: el propio texto dice que no hay tope global de la cadena. La solución encaja con las decisiones ya tomadas: reutiliza el `handoff_count` en `request_metadata` que el diseño ya propaga y se aplica en el `GovernancePlugin` que el diseño ya tiene. Se adopta solo el tope de saltos; se deja fuera la fecha límite absoluta (`deadline_epoch`) porque exige relojes que coincidan entre servicios y añade un modo de falla. El brazo pesado (contador compartido) y la acción de la llave de replay sobre el interruptor manual no se adoptan, por lo dicho arriba. Los hallazgos sobre la arista de vuelta del diagrama y los valores de `disallow_transfer_*` pertenecen a B-2 y no se tocan aquí. El valor inicial (8 saltos) es provisional: lo fija T-0 con el costo medido.
*   ***Proposed Edit:***
    *   Location: **Componente 2, primer viñeta ("Tope duro")** (línea 138)
        Change: añadir al final: "Además, un tope de saltos fijo, `HARD_MAX_HANDOFFS`, se aplica en cada agente cualesquiera sean las banderas: el plugin rechaza continuar cuando `handoff_count` llega a ese valor y termina la sesión con el estado `LOOP_CAP`. Peor caso de un bucle de una sola cadena: `HARD_MAX_HANDOFFS` por `HARD_MAX_USD_PER_SESSION` (valores iniciales, 8 por USD 0.25, es decir USD 2.00 como máximo); T-0 fija ambos valores."
    *   Location: **Componente 2, segunda viñeta ("Con `GOVERNANCE_ENABLED`")** (línea 139)
        Change: reemplazar el comienzo por: "`handoff_count` se envía siempre en `request_metadata` (el cliente envía 0 en la primera llamada). Con `GOVERNANCE_ENABLED`, el tope baja a `max_handoffs=3`: cada agente incrementa el contador y, si supera ese valor, termina la sesión con un error controlado y el estado `LOOP_CAP`. Si una llamada llega sin `handoff_count`, el agente receptor falla cerrado: la trata como si hubiera llegado al tope y termina con `LOOP_CAP`." Mantener el resto de la viñeta (presupuesto de la sesión con `BLOCKED_BY_BUDGET`).
    *   Location: **G7** (línea 40)
        Change: añadir tras "dentro de cada agente desplegado": "(topes de llamadas, de gasto y de saltos)".
    *   Location: **G6** (línea 39)
        Change: reemplazar "con el baseline definido (número de saltos o gasto donde se detuvo el bucle)" por "con el baseline definido: el bucle vulnerable se detiene por el tope de saltos `HARD_MAX_HANDOFFS`, y se reporta el número de saltos y el gasto observados".
    *   Location: **The Problem, hecho 6** (línea 28)
        Change: añadir al final: "Por eso hay un tope de saltos fijo en cada agente, además del tope de llamadas y de gasto, porque los dos últimos se cuentan por proceso y pueden reiniciarse en cada salto."
    *   Location: **Condiciones de falla** (líneas 155-158)
        Change: añadir una viñeta: "Si cada salto A2A abre una sesión nueva y reinicia los contadores locales, el tope de saltos es la única defensa de la cadena. T-0 comprueba que un par de agentes desplegados en bucle se detiene en `HARD_MAX_HANDOFFS`, si hay una sesión nueva por salto y si `custom_metadata` sobrevive al salto."
    *   Location: **Entrada 6, `config.py`** (línea 313)
        Change: añadir `HARD_MAX_HANDOFFS = 8` a la lista de valores iniciales que T-0 reemplaza.
    *   Location: **Entrada 12, `agents/governance.py`** (línea 345)
        Change: añadir: "El plugin lee `handoff_count` en cada llamada recibida, aplica `HARD_MAX_HANDOFFS` siempre y `max_handoffs` solo con `GOVERNANCE_ENABLED`, y falla cerrado si falta el contador. Función pura nueva: `check_handoffs(count, governance_enabled, cfg) -> PolicyStatus | None`."
    *   Location: **Entrada 41, `scripts/t0_smoke.py`** (línea 499)
        Change: añadir la prueba descrita en "Condiciones de falla" (un par de agentes desplegados en bucle debe detenerse en el tope de saltos, con el costo real medido, antes de cualquier ejecución de S1 vulnerable).

### [Issue 2] [`egm-comprehension`, `egm-zoom-out`] - Severity: Blocker

*   **Título:** El mecanismo de autorización del Acto 2b se describe de tres formas incompatibles. Fusiona 6.1 (etapa 6) y el Blocker de la etapa 8 (escalado desde el Major 5.4 de la etapa 5).
*   **Affected Scope:** [Lines 13, 41, 61, 128, 141](docs/designs/agentes-al-limite-devfest-2026.md#L13-L141) (Overview, G8, pregunta abierta de propagación, diagrama, componente 3); [Alternativas K y L](docs/designs/agentes-al-limite-devfest-2026.md#L249-L255)
*   **Discrepancy Description:** El Overview, el diagrama y G8 describen un scope `finance:write` con "403 si no hay scope". El componente 3 describe un egreso denegado por defecto y una regla DENY para el principal de `research_agent` sobre la herramienta `approve_refund`. El scope `finance:write` nunca se define como artefacto (dónde se concede, a quién, cómo se comprueba). Si el egreso se deniega por defecto, algo debe conceder ALLOW a los agentes en modo vulnerable, y eso no se describe. Las líneas 61, 65, 141 y las alternativas K y L llaman a la misma cosa "binding", "IAM binding" o "política de acceso con regla DENY".
*   **Rationale:** Dejar un solo modelo: qué está permitido por defecto, qué añade o quita el interruptor y dónde aparece `finance:write`, si aparece.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Es una falla de comprensión: un lector nuevo no puede reconstruir el mecanismo, así que el documento carece del contexto y no se debe contestar. El mecanismo real ya está decidido por el autor (Gateway real, regla DENY por principal y herramienta, interruptor entre actos) y se documenta en el componente 3; lo que falta es una descripción única y la regla ALLOW. La matriz ALLOW se deriva de las decisiones de la sesión (qué herramienta tiene cada agente), no de información externa. Los nombres exactos de los comandos de `gcloud` y de la configuración los fija T-0 (se trata en M-18).
*   ***Proposed Edit:***
    *   Location: **Componente 3** (línea 141), reemplazar el párrafo completo por el siguiente texto, que pasa a ser la única descripción del mecanismo:
        Change: "**Modelo de autorización del Acto 2b.** Agent Gateway de egreso deniega toda salida de un agente hacia una herramienta salvo la que una regla de acceso permita (`iap.resources.egressViaIAP`). Reglas: (1) ALLOW para el principal de `research_agent` sobre las herramientas `fetch_ticket_attachment` y `approve_refund` del servidor MCP registrado (en el escenario B `research_agent` tiene `approve_refund` a propósito); (2) ALLOW para el principal de `validator_finance_agent` sobre `approve_refund`; (3) ningún ALLOW de herramientas de negocio para `triage_agent`; (4) ALLOW de los hosts de plataforma que necesitan los agentes, lista construida antes en `DRY_RUN`. Modo vulnerable: solo existen esas reglas ALLOW. Modo seguro (`ZERO_TRUST_ENABLED`): se añade una regla DENY sobre `approve_refund` para el principal de `research_agent`; el DENY se evalúa antes que el ALLOW, y la llamada devuelve el 403 del Gateway (la documentación menciona también un 498 para llamadas de plataforma no permitidas: T-0 confirma cuál). Alternar `ZERO_TRUST_ENABLED` es añadir o quitar esa regla DENY (un cambio de IAM que tarda unos minutos), así que se hace entre actos. En todo el documento, este objeto se llama 'regla DENY de la política de acceso', no 'binding'. Cada agente se despliega con `identity_type=AGENT_IDENTITY`; su principal tiene la forma `principal://agents.global.org-<ORG>.system.id.goog/resources/aiplatform/projects/<NUM>/locations/<REGION>/reasoningEngines/<ID>` (con `proj-<NUM>` si no hay organización), y un redespliegue da un principal nuevo sin heredar permisos. Se usa un DENY explícito, y no solo la ausencia de ALLOW, porque se evalúa primero y hace del interruptor una sola regla visible. El Gateway no valida argumentos como el monto."
    *   Location: **Overview** (línea 13), **G8** (línea 41), **diagrama del Technical Plan** (línea 128)
        Change: sustituir "scope `finance:write`" y "403 si no hay scope" por "regla DENY de la política de acceso sobre `approve_refund` para `research_agent`" y "403 si hay una regla DENY".
    *   Location: **Pregunta abierta de propagación** (línea 61), **Alternativas K y L** (líneas 249-255), **línea 65**
        Change: reemplazar "binding", "binding de IAM" y "alternar el binding" por "regla DENY de la política de acceso".
    *   Location: **Entrada 15, `deploy/configure_gateway.py`**
        Change: añadir que crea la matriz ALLOW anterior además de la regla DENY, leyendo los principales de `deploy/agents.json`.

### [Issue 3] [`egm-zoom-out`] - Severity: Major

*   **Título:** Elementos marcados REAL que escribe el propio código de la demo (5.5, etapa 5).
*   **Affected Scope:** [Lines 13, 38, 141, 389](docs/designs/agentes-al-limite-devfest-2026.md#L13-L389) (Overview, G5, componente 3, `tools/client.py`)
*   **Discrepancy Description:** El texto en pantalla "403 Forbidden - Identity Scope Mismatch" lo escribe `tools/client.py`, no lo devuelve el Gateway. La respuesta real documentada es "Egress request is not authorized", o un 498 en algunas páginas. Una insignia REAL sobre un texto que fabricó el autor contradice G5 y el principio de honestidad del diseño. El Overview dice además que Identity y Gateway aplican el scope `finance:write`.
*   **Rationale:** Reescribir "scope `finance:write`" para describir lo que hace el Gateway (una denegación por identidad y herramienta), o marcar el nombre del scope como etiqueta narrativa. Mostrar el texto real de respuesta del Gateway y mapearlo a un estado, en vez de sintetizar "Identity Scope Mismatch" en un envoltorio. El resultado estructurado puede quedarse para el modelo si el texto mostrado es el real.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Es válido y verificable en el documento: la entrada 20 dice que `tools/client.py` traduce el 403 a `{"error": "403 Forbidden - Identity Scope Mismatch", ...}`. La redacción del Overview se corrige con el Issue 2. La parte del texto mostrado se arregla aquí. Mantener el diccionario estructurado para el modelo es compatible con el principio de no inducir reintentos, pero el texto que ve la audiencia debe ser el que devolvió el Gateway.
*   ***Proposed Edit:***
    *   Location: **Entrada 20, `tools/client.py`**
        Change: reemplazar la oración sobre el 403 por: "Envuelve las dos llamadas MCP a través del Gateway. Cuando el Gateway deniega una llamada, devuelve al modelo un resultado estructurado `{"policy_status": "IDENTITY_VIOLATION", "gateway_status": <código recibido>, "gateway_message": <texto recibido sin modificar>}` en lugar de una excepción. El dashboard muestra `gateway_message` tal como llegó; el texto no se fabrica. Si el código recibido es 498, se registra como `gateway_status: 498` y el estado queda por definir en T-0."
    *   Location: **G5** (línea 38)
        Change: añadir: "El texto de un bloqueo del Gateway se muestra tal como lo devolvió el Gateway; si algún texto lo escribe código de la demo, la insignia no puede ser REAL."

### [Issue 4] [`egm-design`, `egm-style`] - Severity: Major

*   **Título:** "scope `finance:write`" nombra un mecanismo que el diseño no usa (7.11, etapa 7).
*   **Affected Scope:** [Lines 13, 41, 128, 141](docs/designs/agentes-al-limite-devfest-2026.md#L13-L141)
*   **Discrepancy Description:** El mecanismo del plan es una regla DENY de egreso sobre el nombre de herramienta `approve_refund` para el principal de `research_agent`. No hay un scope OAuth ni un claim de token, y el "403 si no hay scope" del diagrama no coincide con un DENY que se dispara cuando existe la regla. El egreso se deniega por defecto, así que un DENY sobre una sola herramienta puede leerse como el reproche de teatro ("simplemente no registres la herramienta") que ya recibió el escenario B, y "ZERO_TRUST" sobrestima un único DENY.
*   **Rationale:** Definir "scope" como abreviatura de "permiso sobre `approve_refund`" o reemplazarlo por el mecanismo real, y usar un solo nombre. Abordar la crítica de teatro explícitamente, por ejemplo explicando por qué se usa DENY y no la ausencia de ALLOW.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Es válido: el nombre `finance:write` no existe en el mecanismo del plan. El Issue 2 ya reemplaza el nombre y explica el DENY explícito. Lo que añade este hallazgo es reconocer la limitación a la audiencia, en coherencia con el principio de honestidad del diseño y con el hecho de que el escenario B es una puesta en escena declarada: `research_agent` tiene `approve_refund` a propósito, y la identidad decide la autorización. No se cambia el escenario; se declara.
*   ***Proposed Edit:***
    *   Location: **Componente 3**, tras el párrafo del Issue 2
        Change: añadir: "`finance:write` es una etiqueta narrativa de la charla para decir 'permiso de escribir en finanzas'; en la configuración no existe un scope con ese nombre, y el permiso se expresa como las reglas ALLOW y DENY de arriba. El escenario B es una puesta en escena declarada: `research_agent` tiene `approve_refund` registrado a propósito para mostrar que la identidad, y no el registro de la herramienta, decide la autorización. La diapositiva de limitaciones lo dice, junto con que un DENY sobre una herramienta no cubre el caso del confused deputy."
    *   Location: **G8 y G10** (líneas 41 y 43)
        Change: reemplazar las menciones de `finance:write` por "regla DENY de la política de acceso" y mantener `finance:write` solo entre comillas como etiqueta narrativa, la primera vez que aparece.

## Resumen

| Categoría | Cantidad |
| --- | --- |
| PROPOSE FIX | 4 |
| CONTEST | 0 |
| ESCALATE | 0 |
| DECLINE | 0 |

Los puntos de B-2 que aparecen mezclados en los hallazgos de esta pasada (la arista de vuelta del diagrama, `disallow_transfer_*`, el orden de despliegue, el reemplazo de `remote_handoff` por `a2a_request_meta_provider`) **no se tocan** y quedan para B-2.
