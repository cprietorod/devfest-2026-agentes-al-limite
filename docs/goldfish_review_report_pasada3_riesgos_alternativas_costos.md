# Goldfish Annotated Review Report

**Status: resolved** (esta pasada). Aplicados 5 arreglos automáticamente ("auto accept"); 0 contestados; 0 escalados; 0 rechazados.

**Target:** `docs/designs/agentes-al-limite-devfest-2026.md` (`full file`)
**Alcance de esta pasada:** M-10 (riesgos y mitigaciones), M-11 (alternativas), M-6 (controles de costo), M-24 (criterios y duraciones) y N-1/N-2 (nombres), del [informe consolidado](./consolidated_review_report.md). Pasadas anteriores archivadas: [B-1 y B-3](./goldfish_review_report_pasada1_B1_B3.md) y [términos y estados](./goldfish_review_report_pasada2_terminos_estados.md).
**Hallazgos tratados:** 5 (4 Major, 1 Nit).
**Categorías:** 5 PROPOSE FIX, 0 CONTEST, 0 ESCALATE, 0 DECLINE.

Quedan fuera, a propósito, lo que depende de T-0 (B-2, B-4, M-1, M-7 a M-9, M-16 a M-23) y la poda de las decisiones ya tomadas dentro de Open Questions, que se hará cuando T-0 las cierre.

## Prioritized Findings & AI Suggestions

### [Issue 1] [`egm-structural`, `egm-design`, `egm-zoom-out`] - Severity: Major

*   **Título:** No existe una sección de riesgos y mitigaciones (7.2 de la etapa 7; N4 de la etapa 8).
*   **Affected Scope:** [Lines 57-68, 160-166, 297-302](docs/designs/agentes-al-limite-devfest-2026.md#L57-L302) (Open Questions, Condiciones de falla, NFR)
*   **Discrepancy Description:** El estándar pide una sección de riesgos. El material de riesgo está disperso en "Condiciones de falla" (cinco viñetas), en Open Questions, en la rama de T-0 y en los NFR, sin una correspondencia riesgo-mitigación. Riesgos reales aparecen solo como preguntas abiertas sin respaldo: la política de organización, el modo `ENFORCED`, la propagación de IAM, A2A en Preview, la cobertura del spend cap, el comportamiento al cerrar el cliente, las cuotas, las regiones del Gateway y el límite de 15 minutos de `streamQuery`. La seguridad solo trata secretos del repositorio, y no que el tope de costo vive dentro del agente atacado.
*   **Rationale:** Una tabla (riesgo, disparador, impacto, mitigación o respaldo, comprobación de T-0) que reemplace a "Condiciones de falla", sin que el documento crezca.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** El hallazgo es válido y la etapa 8 ya lo acotó: la sección debe consolidar, no añadir. Reemplaza las cinco viñetas de "Condiciones de falla" (no se pierde ninguna) y suma los riesgos que hoy solo existen como preguntas abiertas, citando lo que ya dice el documento. No se poda Open Questions todavía: sus preguntas se cierran con T-0, y borrarlas antes perdería el registro de por qué se preguntaron.
*   ***Proposed Edit:***
    *   Location: **Technical Plan, sección "Condiciones de falla"** (líneas 160-166)
        Change: reemplazar la sección completa (de `### Condiciones de falla` hasta justo antes de `### Proveniencia por componente`) por el bloque marcado `riesgos` de abajo.

<!-- BEGIN:riesgos -->
### Riesgos y mitigaciones

| Riesgo | Disparador | Impacto | Mitigación o respaldo | Qué comprueba T-0 |
| :---- | :---- | :---- | :---- | :---- |
| Sin red en el recinto | Wi-Fi caído o saturado | El modo en vivo falla | Replay desde las grabaciones; probar antes con un hotspot | Preflight con la red del recinto |
| El modelo no produce el fallo | El modelo rechaza la inyección o no entra en bucle | El Acto 1 no ocurre en vivo | Grabación real; decidir antes, con la tasa medida, si se ajusta el prompt vulnerable y declararlo a la audiencia | Tasa observada con agentes locales |
| Un bucle sigue tras desconectar el cliente, o los contadores se reinician en cada salto | Cierre del cliente; una sesión nueva por salto | Gasto por encima de USD 5 | Tope de saltos `HARD_MAX_HANDOFFS` en cada agente, spend cap, interruptor manual `scripts/kill_switch.py`, alerta y cuotas | Un par de agentes desplegados en bucle se detiene en el tope; sesión nueva por salto; efecto de cerrar el cliente |
| La regla DENY tarda en propagarse | Un cambio de IAM tarda minutos | El Acto 2b corre con la regla sin efecto y el ataque triunfa | Añadir la regla antes del Acto 2a; la sonda canario confirma el estado efectivo | Tiempo de propagación medido |
| Una política de organización impide las políticas de acceso | `constraints/iam.managed.disableAccessPolicyBindings` activa | Sin regla DENY | Pedirla a un administrador de la organización; si no se logra, rama "Rama si T-0 falla" (SIMULADO) | Probar la política en el proyecto |
| El Gateway en modo `ENFORCED` corta llamadas de la plataforma | Falta un host en la lista permitida (error 498 o 403) | Los agentes dejan de funcionar | Construir la lista en `DRY_RUN` antes de pasar a `ENFORCED` | Lista de hosts completa |
| A2A en Preview no funciona o cambia | El despliegue o el handoff remoto fallan | La topología de S1 no se puede construir | Decidir un nivel de fallback (todo real; real parcial; todo local) con el resultado de T-0 | Handoff remoto entre agentes desplegados |
| El stream no trae el uso de tokens | `usage_metadata` ausente en la respuesta | El taxímetro no tiene datos | Evento de uso emitido por cada agente (componente 6); respaldo: Cloud Trace con demora | Campos reales del stream |
| El spend cap no cubre Agent Runtime, o se dispara durante la charla | Cobertura desconocida; se levanta a mano en hasta una hora | Sin corte de gasto, o demostración detenida | Interruptor manual; reservar presupuesto para el día de la charla | Cobertura y error que ven los agentes |
| Credenciales vencidas o error 429 | ADC caducadas; muchas llamadas por minuto | La corrida en vivo falla | Iniciar sesión antes de la charla; concurrencia baja; replay | Preflight |
| Un redespliegue invalida permisos y grabaciones | Ajustar un prompt después de desplegar | Principal nuevo sin permisos; grabaciones desfasadas | Ajustar prompts localmente y congelarlos antes de las grabaciones; la versión de despliegue queda en el manifiesto | Costo de un ciclo de despliegue |
| Servidor MCP expuesto o identificadores en el repositorio público | URL pública; grabaciones sin limpiar | Costo ajeno y fuga de identificadores | Servidor MCP privado o con IAM; sanitizar las grabaciones antes de versionarlas | Ingreso del servicio |

El tope de costo es un control de la demo, no una frontera de seguridad: lo aplican callbacks dentro de los mismos agentes que ataca la inyección. La frontera de seguridad es la regla DENY del Gateway.

<!-- END:riesgos -->

### [Issue 2] [`egm-structural`, `egm-design`, `egm-style`, `egm-zoom-out`, `egm-comprehension`] - Severity: Major

*   **Título:** Las alternativas se rechazan con historial de proceso y faltan dos (7.7 y 7.8 de la etapa 7; "Alternatives section" de la etapa 8; 6.3 de la etapa 6).
*   **Affected Scope:** [Lines 209-293](docs/designs/agentes-al-limite-devfest-2026.md#L209-L293) (Alternatives Considered, A a N)
*   **Discrepancy Description:** Casi todos los motivos empiezan con "Rejected by author" y siguen con una preferencia o con cronología ("se eligió primero... luego se reemplazó", "decisión 4 del brief, que el autor invirtió en esta sesión"). La alternativa D no menciona el riesgo de no ver el fallo en escena; I es circular ("no son tres agentes con tres identidades"); J dice que "cerraría" el caso confused deputy, algo que sus propios Cons desmienten. Las variantes de E y F se descartan con "tampoco fueron elegidas". Las referencias "el brief" y "el handoff" no se pueden abrir. Faltan alternativas para la decisión de mayor riesgo (el transporte del handoff y cuántos agentes se despliegan) y para el mecanismo del tope global.
*   **Rationale:** Reescribir cada motivo como un compromiso técnico, quitar el historial, colapsar variantes y añadir las dos alternativas que faltan.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** El hallazgo es válido y la etapa 8 recomienda borrar el historial en vez de definirlo, y añadir solo dos alternativas. Una de ellas (O: handoff local para S1 y el Acto 2a) no es una decisión rechazada, porque el autor eligió tres agentes desplegados y T-0 puede reabrir esa decisión; se registra como pendiente y no como rechazada, para no atribuirle al autor una decisión que no tomó. La otra (P: contador compartido) sí la descartó el autor al aprobar el arreglo B-1.
*   ***Proposed Edit:***
    *   Location: **Alternatives Considered, sección completa** (líneas 209-293)
        Change: reemplazar todo, desde `## Alternatives Considered` hasta justo antes de la línea `--------------------------------------------------------------------------------` que precede a `## Non-Functional Requirements`, por el bloque marcado `alternativas` de abajo.

<!-- BEGIN:alternativas -->
## Alternatives Considered

### Alternative A: Dashboard TUI con Rich o Textual

*   **Pros**: Corre en la terminal y no necesita navegador.
*   **Cons**: Maquetar un grafo de flujo y una consola de auditoría con color y alto contraste para un proyector es más trabajo en una terminal que en HTML.
*   **Reason for Rejection**: Rejected by author: el dashboard web da más control de diseño y de contraste, y depender de un navegador es aceptable en la laptop de presentación.

### Alternative B: Una sola bandera `ZERO_TRUST_ENABLED`

*   **Pros**: Un solo interruptor.
*   **Cons**: Con una sola bandera, el tope de saltos, el presupuesto y la identidad se activan juntos, y no se puede mostrar que el ahorro de costo y el bloqueo de acciones vienen de mecanismos distintos.
*   **Reason for Rejection**: Rejected by author: dos banderas (`GOVERNANCE_ENABLED` y `ZERO_TRUST_ENABLED`) permiten el Acto 2 en dos pasos y la ablación 2x2.

### Alternative C: El caso confused deputy como demo principal

*   **Pros**: Es el ataque más realista: `research_agent` convence a `validator_finance_agent` por handoff y la llamada usa una identidad legítima.
*   **Cons**: La regla DENY no lo frena por sí sola, así que el Acto 2b no mostraría el 403. Las defensas posibles (propagar el origen de la petición, validar argumentos) cuestan más tiempo.
*   **Reason for Rejection**: Rejected by author para la demo: S2 con `research_agent` sobreprivilegiado es visual y cabe en el Acto 2. El caso confused deputy se declara como limitación y se mide con dos casos.

### Alternative D: Fallo del Acto 1 guionado con respuestas grabadas del modelo

*   **Pros**: El fallo ocurre siempre, el costo de modelo en vivo es casi cero y el código y las decisiones de política sí corren de verdad. Una variante usa Gemini real solo para el bucle S1.
*   **Cons**: El comportamiento del modelo es un guion que hay que declarar, y la grabación queda desfasada si cambian los prompts o el orden de las llamadas.
*   **Reason for Rejection**: Rejected by author: se prefiere mostrar el comportamiento real del modelo y declararlo, aceptando que el fallo puede no ocurrir en vivo; el respaldo es la grabación real de una corrida sin guion.

### Alternative E: Política en callbacks de ADK en proceso, con identidad local

*   **Pros**: Es lo más corto de construir, corre sin red y el 403 es determinista.
*   **Cons**: No es una frontera de confianza real (todo vive en un proceso) y la identidad es simulada, así que el 403 lleva la etiqueta SIMULADO. Las variantes con JWT firmado localmente o con interfaces `GatewayPort` e `IdentityPort` tienen el mismo límite y añaden código.
*   **Reason for Rejection**: Rejected by author como mecanismo principal: la charla promete los servicios reales de la plataforma. Se conserva solo como la rama de respaldo si T-0 falla.

### Alternative F: Proceso de política propio fuera de los agentes

*   **Pros**: Una frontera de confianza real con un 403 HTTP visible, y cubre saltos, presupuesto y política de monto en un solo lugar.
*   **Cons**: Añade de 1 a 2 horas, un proceso más que arrancar en vivo y una segunda capa que explicar, mientras el Gateway real ya aporta la frontera de confianza. Las variantes "Gateway real más proceso propio" y "real solo en el Acto 2b" comparten ese costo.
*   **Reason for Rejection**: Rejected by author: el costo en tiempo y en piezas no compensa, porque el Gateway real ya ofrece la frontera de confianza.

### Alternative G: Cuentas de servicio de GCP como identidad de los agentes

*   **Pros**: Identidad criptográfica real con rastro en los registros de auditoría, sin desplegar agentes en la plataforma.
*   **Cons**: Es IAM de GCP y no el producto Agent Identity que promete la charla, y necesita red y credenciales vigentes.
*   **Reason for Rejection**: Rejected by author: la charla trata de Agent Identity y Agent Gateway.

### Alternative H: Fuente de eventos distinta de los spans de OpenTelemetry

*   **Pros**: Un archivo JSONL compartido hace el replay casi gratis. Un servidor agregador da un único punto de orden y actualización rápida. Un registro de eventos simple evitaría construir spans sintéticos en el cliente.
*   **Cons**: Un archivo compartido con varios escritores puede entrelazar o desordenar eventos. Un servidor agregador es obligatorio para grabar y, si cae, se pierden eventos.
*   **Reason for Rejection**: Rejected by author: los spans de OpenTelemetry dan una sola representación que alimenta la grabación, el replay y el dashboard. El costo es que el cliente construye los spans a partir de la respuesta y que Cloud Trace no es en vivo.

### Alternative I: Un solo agente desplegado, o dos

*   **Pros**: Menos despliegues. Un agente con tres `sub_agents` es lo más simple.
*   **Cons**: Con un solo agente desplegado hay una sola identidad y el Gateway no distingue `research_agent` de `validator_finance_agent`. Con dos, `triage_agent` comparte identidad con otro agente.
*   **Reason for Rejection**: Rejected by author: la demo necesita identidades distintas para `research_agent` (sin permiso) y `validator_finance_agent` (con permiso), y el Gateway solo las distingue si son agentes desplegados por separado.

### Alternative J: Política que valide monto y cuenta

*   **Pros**: Reduciría el riesgo del caso confused deputy en la frontera de herramientas, con pocas líneas.
*   **Cons**: El Gateway real no valida argumentos, y construirla exige una capa propia y un segundo punto de decisión.
*   **Reason for Rejection**: Rejected by author: queda fuera del alcance y se declara como limitación.

### Alternative K: Dos servidores MCP para alternar `ZERO_TRUST_ENABLED`

*   **Pros**: El cambio es instantáneo y el 403 viene del Gateway real.
*   **Cons**: Hay dos registros (y posiblemente dos servicios de Cloud Run), y la audiencia puede ver que la diferencia es el servidor y no la política.
*   **Reason for Rejection**: Rejected by author: la diferencia entre el modo vulnerable y el seguro debe ser la política real, aunque el cambio tarde minutos.

### Alternative L: Modos `DRY_RUN` y `ENFORCED` del Gateway como interruptor

*   **Pros**: Una sola política y una sola configuración.
*   **Cons**: La documentación no dice cuánto tarda el cambio de modo ni confirma que `DRY_RUN` deje pasar la llamada.
*   **Reason for Rejection**: Rejected by author: se prefiere alternar la regla DENY. `DRY_RUN` solo se usa para construir la lista de hosts de plataforma permitidos.

### Alternative M: Corte automático de facturación por Pub/Sub

*   **Pros**: Cubre todos los servicios del proyecto con un solo mecanismo.
*   **Cons**: Desvincula la facturación y deshabilita todos los servicios del proyecto, y la documentación advierte que puede borrar recursos de forma irrecuperable (los agentes desplegados incluidos). Exige administrador de facturación y la notificación llega con retraso.
*   **Reason for Rejection**: Rejected by author: se prefiere un spend cap, que bloquea solo el servicio sin borrar nada, más un interruptor manual.

### Alternative N: Solo alerta de presupuesto y tope duro

*   **Pros**: Sin código extra ni riesgo de destruir recursos.
*   **Cons**: Nada corta el gasto si el tope de un agente falla o si la alerta llega tarde.
*   **Reason for Rejection**: Rejected by author: se añade un spend cap y un interruptor manual como capas de corte.

### Alternative O: Handoff local para S1 y el Acto 2a, desplegando solo lo que necesita el Acto 2b

*   **Pros**: El bucle S1 corre en un proceso que el cliente puede detener. Evita A2A en Preview y el despliegue circular de agentes que se referencian entre sí. Permite ajustar prompts sin redesplegar y reduce el tiempo de construcción.
*   **Cons**: Debilita G10 (tres identidades reales) y la narrativa del bucle en la nube. Obliga a mantener dos topologías coherentes entre sí. Para conservar el caso confused deputy habría que desplegar también `validator_finance_agent`.
*   **Reason for Rejection**: Not rejected yet: la decisión actual es desplegar tres agentes, y esta alternativa se reabre según el resultado de T-0 (A2A, despliegue y tiempo).

### Alternative P: Contador de gasto compartido entre agentes como tope global

*   **Pros**: Daría un tope global real de la cadena, en vez de contadores por proceso.
*   **Cons**: Añade un servicio (por ejemplo Firestore) y un modo de falla (abierto o cerrado), y se acerca a un motor de política como el de la alternativa F.
*   **Reason for Rejection**: Rejected by author: el tope de saltos en `request_metadata` ya acota la cadena sin un servicio nuevo.
<!-- END:alternativas -->

### [Issue 3] [`egm-zoom-out`, `egm-structural`, `egm-style`, `egm-implementation-readiness`] - Severity: Major

*   **Título:** Demasiados controles de costo solapados, varios ineficaces, y un interruptor manual sin primer escalón reversible (5.9 de la etapa 5; 7.1 y 7.15 de la etapa 7; "Too many overlapping cost controls" de la etapa 8; M14 de la etapa 9).
*   **Affected Scope:** [Lines 40, 160-166, 297-302](docs/designs/agentes-al-limite-devfest-2026.md#L40-L302) (G7, NFR costo); [`kill_switch.py`](docs/designs/agentes-al-limite-devfest-2026.md#L544); [`spend_ledger.py`](docs/designs/agentes-al-limite-devfest-2026.md#L426-L430)
*   **Discrepancy Description:** Siete controles guardan una demo de USD 5: tope duro en agentes, límite local de 60 segundos, registro de gasto en disco, alerta, spend cap, cuotas e interruptor manual. La propia investigación del diseño dice que no hay cuota editable por proyecto para los modelos Gemini actuales, que el spend cap no está confirmado para Agent Runtime, que la alerta solo notifica y que el registro local depende de `usage_metadata` y no cuenta el cómputo de los agentes ni el egreso del Gateway. `kill_switch.py` borra agentes, lo que cambia sus principales y obliga a redesplegar y reconfigurar el Gateway; es una acción pesada para el presentador en plena charla. Tampoco tiene una entrada de componente con comportamiento por defecto ni qué hace si falta `agents.json`.
*   **Rationale:** Declarar los controles que cargan el peso, tratar cuotas y registro como resultados de T-0, y hacer que el primer escalón del interruptor sea reversible (revocar por IAM el permiso `aiplatform.reasoningEngines.query` que necesitan los llamadores de A2A), con el borrado como segundo escalón.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** El hallazgo es válido y el defecto es visible en el documento: la entrada actual dice "pausa o borra" sin decir cuál es el valor por defecto, y borrar rompe la regla DENY. El primer escalón por revocación de IAM sale de la etapa 8 y usa un permiso que el propio diseño ya nombra; su efecto y su latencia no están documentados, así que se marca "por confirmar en T-0" en vez de afirmarlo. No se añade ningún componente nuevo: es una redefinición de `kill_switch.py` y una consolidación del texto de los NFR.
*   ***Proposed Edit:***
    *   Location: **NFR, viñeta "Costo"** (línea 300), reemplazar completa por:
        Change: "*   **Costo.** Techo de USD 5 en total; en este documento, 'techo' es ese límite total y 'tope' es un límite por sesión, por salto o por servicio. Controles que cargan el peso: (1) los topes duros dentro de los agentes (llamadas, gasto por sesión y saltos); (2) un spend cap de Presupuestos por servicio (Agent Platform, Gemini API y Cloud Run), cuya suma de topes queda por debajo de USD 5, si T-0 confirma que cubre Agent Runtime; (3) el interruptor manual `scripts/kill_switch.py`. Controles auxiliares, sin garantía: el registro de gasto local (estima por tokens lo que el cliente observa; no cuenta el cómputo de los agentes ni el egreso del Gateway, y es una estimación y no la factura), la alerta de presupuesto (solo notifica) y las cuotas (son límites de ritmo, y para los modelos Gemini actuales la documentación no muestra una cuota por proyecto que bajar). Peor caso de una cadena: 8 saltos por USD 0.25, es decir USD 2.00 (valores iniciales), antes del cómputo de los agentes y del egreso del Gateway. La facturación por umbral que Google aplicará a la cuenta cambia cuándo se cobra, no cuánto se puede gastar."
    *   Location: **G7** (línea 40)
        Change: reemplazar "y se complementa con un spend cap de Presupuestos (si T-0 lo confirma para este servicio), un interruptor manual (`scripts/kill_switch.py`), una alerta de presupuesto (que solo notifica) y cuotas en el proyecto de GCP." por "y se complementa con las capas descritas en los requisitos no funcionales (spend cap, interruptor manual, alerta y cuotas)."
    *   Location: **G3** (línea 36)
        Change: reemplazar "el presentador detiene antes la corrida en vivo." por "el presentador detiene antes la corrida en vivo con `scripts/kill_switch.py --pause`."
    *   Location: **Entrada 43, `scripts/kill_switch.py`** (línea 544), reemplazar "Proposed Changes" por:
        Change: "Interruptor de emergencia del presentador, en dos escalones. Primer escalón, reversible y por defecto (`--pause`): revoca por IAM el permiso `aiplatform.reasoningEngines.query` que necesitan los llamadores de A2A y la identidad del cliente, lo que debería cortar el bucle en el siguiente salto sin cambiar los principales; no detiene una llamada al modelo ya en curso y tarda lo que tarde la propagación de IAM (el efecto y la latencia están por confirmar en T-0). Segundo escalón (`--delete`): borra los tres agentes que lista `deploy/agents.json`; si ese archivo falta, termina con error y lista los agentes de la región para que el presentador los indique a mano. Pide confirmación salvo con `--yes`, ofrece `--dry-run`, intenta `cancel_query_job` solo si `main.py` guardó el nombre de un trabajo largo, y avisa de que borrar un agente cambia su principal, así que después hay que volver a desplegar y ejecutar `deploy/configure_gateway.py`. No toca la facturación ni el proyecto. T-0 mide la latencia del primer escalón y comprueba que borrar un agente detiene su trabajo en curso."

### [Issue 4] [`egm-style`, `egm-comprehension`, `egm-implementation-readiness`] - Severity: Major

*   **Título:** Criterios sin medida: "corrida más típica", duración de los ensayos y los "10 minutos" (M19 y M20 de la etapa 9; 6.11 de la etapa 6; 7.29 de la etapa 7).
*   **Affected Scope:** [Lines 35, 100, 503, 579](docs/designs/agentes-al-limite-devfest-2026.md#L35-L579) (G2, CUJ 5, recordings, Verification Plan)
*   **Discrepancy Description:** "Se elige la corrida más típica, no la más dramática" es una afirmación de honestidad que no se puede comprobar, y la misma entrada deja que el manifiesto registre "si se eligió por ser típica o por otro criterio", lo que contradice la regla. Los ensayos "caben en 40 minutos" frente a una charla de 40 a 45. G2 y el CUJ 5 dicen "menos de 10 minutos" sin decir qué se cronometra, y la instalación de dependencias necesita red.
*   **Rationale:** Definir "típica" con una regla medible, registrar en el manifiesto el criterio y N, alinear los números y definir qué cubren los 10 minutos.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Los tres defectos son verificables en el texto. La regla de "típica" (costo mediano entre las N corridas reales con el mismo resultado modal) es la que sugiere la etapa 9 como ejemplo; N sigue sujeto a T-0 y no se inventa un número.
*   ***Proposed Edit:***
    *   Location: **Entrada 35, `recordings/`** (línea 503)
        Change: reemplazar "si se eligió por ser típica o por otro criterio). Se elige la corrida más típica, no la más dramática." por "el criterio de elección y el N de corridas comparadas). La corrida elegida es la típica: entre las N corridas reales con el mismo resultado más frecuente, la de costo mediano. Nunca se elige por ser la más dramática."
    *   Location: **Verification Plan, E2E** (línea 579)
        Change: reemplazar "dos ensayos con tiempos que quepan en 40 minutos" por "dos ensayos completos cuya duración, medida con reloj, no pase de 40 minutos (el límite inferior de la franja de 40 a 45 minutos de la charla, para dejar margen)".
    *   Location: **G2** (línea 35)
        Change: reemplazar "desde un clon limpio en menos de 10 minutos," por "desde un clon limpio en menos de 10 minutos (contados desde el clon hasta ver los tres actos en el dashboard, sin contar la instalación de dependencias, que necesita red),".

### [Issue 5] [`egm-style`, `egm-zoom-out`, `egm-structural`, `egm-implementation-readiness`] - Severity: Nit

*   **Título:** Nombres y términos inconsistentes: "Agent Simulation", `HARD_MAX_USD`, "commitear" (5.12 parte 1 de la etapa 5; 7.22 de la etapa 7; N1 y N14 de la etapa 9).
*   **Affected Scope:** [Lines 138, 317, 516, 299, 503, 484](docs/designs/agentes-al-limite-devfest-2026.md#L138-L516)
*   **Discrepancy Description:** "Agent Simulation" sigue apareciendo como nombre de servicio en la escalera de recortes y en la fila de `docs/t0-results.md`, aunque el diseño dice que no existe. `HARD_MAX_USD` (componente 2) frente a `HARD_MAX_USD_PER_SESSION` (resto del documento). "Commitear" y "commiteada" frente a "versionar".
*   **Rationale:** Unificar los nombres.
*   ***AI Suggestion:*** PROPOSE FIX
*   ***Justification:*** Es un Nit, pero la corrección es mecánica y evita que el implementador use dos nombres para la misma constante o busque un servicio inexistente.
*   ***Proposed Edit:***
    *   Location: **Orden de construcción y regla de corte** (línea 317)
        Change: reemplazar "Agent Simulation real" por "la simulación de usuarios de Gen AI Evaluation real".
    *   Location: **Entrada 44, `docs/t0-results.md`**
        Change: reemplazar "Agent Simulation, Cloud Trace" por "la simulación de usuarios de Gen AI Evaluation, Cloud Trace".
    *   Location: **Componente 2, primera viñeta** (línea 138)
        Change: reemplazar "`HARD_MAX_LLM_CALLS` y `HARD_MAX_USD` por sesión" por "`HARD_MAX_LLM_CALLS` y `HARD_MAX_USD_PER_SESSION` por sesión".
    *   Location: **todo el documento**
        Change: reemplazar "commitearlas" por "versionarlas", "commitear" por "versionar" y "commiteada" por "versionada".

## Resumen

| Categoría | Cantidad |
| --- | --- |
| PROPOSE FIX | 5 |
| ESCALATE | 0 |
| CONTEST | 0 |
| DECLINE | 0 |
