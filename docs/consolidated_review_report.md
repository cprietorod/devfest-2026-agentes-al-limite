# Informe de revisión consolidado

**Documento revisado:** `docs/designs/agentes-al-limite-devfest-2026.md` (549 líneas)
**Modo:** informe consolidado, cinco etapas sin pausas (5 zoom out, 6 comprensión, 7 crítica, 8 zoom out intermedio, 9 preparación para implementar)
**Fecha:** 2026-11-18
**Contexto dado a los revisores:** `design_validation.md`, `concepts_brief.md`, `brainstorm_context.md` (la etapa 6 leyó solo el documento)

## Veredicto

**El diseño no está listo para implementarse.** Hay 4 bloqueos y 24 hallazgos mayores que se mantienen tras deduplicar 117 hallazgos individuales de las cinco etapas. No se editó el documento durante la revisión, así que los hallazgos de las cinco etapas siguen abiertos.

Los revisores coinciden en dos cosas. La primera es que el tope de gasto de USD 5 no está respaldado contra el bucle entre agentes (S1), que es el escenario que justifica el tope. La segunda es que el mecanismo de autorización del Acto 2b está descrito de tres formas incompatibles. Ninguna de las dos exige rediseñar: son párrafos y un contador que faltan, y se pueden resolver antes de escribir código.

Los revisores no encontraron referencias a código inexistente porque aún no existe código.

## Estado de los revisores

| Etapa | Revisor | Estado |
| --- | --- | --- |
| 5 | `egm-zoom-out` | completado |
| 5 | `egm-inventive-catalyst` | completado |
| 6 | `egm-comprehension` | completado |
| 7 | `egm-design` | completado |
| 7 | `egm-structural` | completado |
| 7 | `egm-style` | completado |
| 8 | `egm-zoom-out` | completado |
| 9 | `egm-implementation-readiness` | completado |
| 9 | `egm-codebase-details` | completado |
| 9 | `egm-style` | completado (no abrió los tres archivos de contexto) |

**Notas sobre los conteos.** Cada etapa informó su propio desglose: 5 (1 Blocker, 9 Major, 4 Nit), 6 (1, 9, 5), 7 (1, 16, 14), 8 (2, 13, 6) y 9 (3, 20, 15). En el archivo de la etapa 7 hay 12 Nits redactados y no 14. En la etapa 8, el revisor declaró "un Blocker" en su veredicto pero su cuerpo escala el modelo de autorización a Blocker, y se contaron dos. Las etapas 6 y 7 partieron de todo el documento o de las líneas 1 a 265; la etapa 9 de las líneas 266 a 548.

## Decisiones que necesitan al autor (conflictos entre etapas)

Los revisores no coinciden en estos puntos, y no resolví ninguno por mi cuenta:

| Tema | Una etapa dice | Otra etapa dice |
| --- | --- | --- |
| Llave de replay | Etapa 7: que la llave de replay también active el interruptor manual | Etapa 8: rechazarlo, porque `kill_switch.py` borra agentes, cambia sus principales y rompe la regla DENY del Gateway. Usar un primer escalón reversible (revocar el permiso `aiplatform.reasoningEngines.query` por IAM) y dejar el borrado como segundo |
| Contador compartido | Etapa 5: variante opcional con un contador de gasto compartido (Firestore o GCS); etapa 7: alternativa a listar | Etapa 8: no adoptarlo, deriva hacia la alternativa F ya rechazada |
| Esquema de eventos | Etapa 5: un registro simple y versionado, OTel solo opcional | Etapa 7: esquema de eventos propio dentro del flujo de OTel. La etapa 8 prefiere la propuesta de la etapa 5 |
| Evaluación | Etapa 5: dos instrumentos (brazo de mecanismo forzado y brazo con modelo real) | Etapa 8: la etapa 5 retira el brazo forzado como requisito; basta separar conteos, declarar n y definir N. El brazo forzado queda opcional |
| Alternativas nuevas y CUJs | Etapa 7: reescribir 14 motivos y añadir 4 o más alternativas y CUJs nuevos | Etapa 8: añadir solo dos alternativas, no añadir CUJs, y eliminar el historial de proceso en vez de definirlo |
| Sección de riesgos | Etapa 7: añadir "Risks & Mitigations" | Etapa 8: consolidar. Debe reemplazar "Condiciones de falla", las decisiones ya tomadas dentro de Open Questions y la escalera de recortes, para que el documento no crezca |
| Separación entre rechazo del modelo y bloqueo de política | Etapa 7: el diseño la dejó caer | Etapa 8: es un hallazgo desactualizado; ya está en `eval/METRICS.md` y en `test_scoring`, y la etapa 7 solo revisó las líneas 1 a 265. Falta subirla a G6 |

## Tareas consolidadas

### 🔴 Bloqueos

**B-1. Acotar el bucle entre agentes con un tope de saltos siempre activo.**
El tope duro actual se cuenta por proceso y por sesión, y el único contador entre agentes (`handoff_count`) solo existe con `GOVERNANCE_ENABLED`. En modo vulnerable nada acota la cadena, y el registro de gasto local no ve el trabajo en el servidor tras desconectarse. Acción: añadir un límite absoluto de saltos y/o una fecha límite, enviados en `request_metadata` y aplicados cualquiera sea el valor de las banderas; que `GOVERNANCE_ENABLED` solo lo baje a `max_handoffs=3`. Definir la línea base vulnerable como "el bucle se detuvo por el tope en N saltos". Añadir a T-0 una prueba de que un par de agentes desplegados en bucle se detiene en la nube, si se abre una sesión nueva por salto y si `custom_metadata` sobrevive al salto.

**B-2. Especificar la topología de S1 y el mecanismo de handoff.**
Solo `triage_agent` recibe `RemoteA2aAgent`, así que no hay arista de vuelta y S1 no puede ocurrir. Faltan el orden de despliegue y la forma de inyectar las URL de los pares (una topología cíclica los necesita), las tarjetas de agente y los ejecutores de la plantilla A2A, los valores de `disallow_transfer_*`, y el texto de instrucciones que hace que S1 ocurra. `remote_handoff` no está en la ruta de llamada de `RemoteA2aAgent`, y el plan no nombra `a2a_request_meta_provider`. Acción: tabla de delegación (quién tiene qué `RemoteA2aAgent`, incluida la arista de bucle), elegir el mecanismo nativo de ADK (plugin más proveedor de metadatos), eliminar `remote_handoff`, fijar un valor por defecto que falle cerrado si falta la bandera, y decir cómo recibe sus banderas el primer agente.

**B-3. Un solo modelo de autorización para el Acto 2b.**
Se describe como un scope `finance:write`, como un egreso denegado por defecto y como una regla DENY por principal y herramienta. El permiso que debe conceder el modo vulnerable nunca se describe, y el texto "403 Forbidden - Identity Scope Mismatch" lo escribe `tools/client.py` y no el Gateway. Acción: un párrafo que nombre el valor por defecto, la regla ALLOW (matriz completa), la regla DENY y qué significa "scope", usar el mismo nombre en todo el documento ("binding" o "política de acceso"), mostrar el texto real del Gateway y mapearlo a un estado en vez de fabricarlo.

**B-4. Camino de despliegue del servicio de herramientas.**
Ningún archivo despliega `tools/` en Cloud Run, y el Dockerfile está sin especificar (el contexto de construcción no incluye `telemetry/`). T-0 necesita el servidor MCP, el Gateway y el interruptor manual, que se construyen después, así que T-0 gasta dinero antes de que existan la alerta, las cuotas y el interruptor. Acción: añadir un paso de despliegue de herramientas y un Dockerfile completo, decir qué piezas de T-0 son desechables y mover el andamiaje de seguridad antes de la primera llamada de pago.

### 🟡 Mayores

**M-1. Niveles de fallback y alcance de T-0.** La pila más arriesgada (tres agentes desplegados, A2A en Preview, Gateway) es la línea base, y el fallback es un solo escalón: "las demás piezas no cambian" no se sostiene si falla A2A o el despliegue. T-0 tiene unas 12 a 15 comprobaciones para una caja de 30 a 45 minutos. Acción: definir niveles (todo real; identidad y Gateway reales con el resto local; todo local y SIMULADO), partir T-0 en T-0a (camino del Acto 2b), T-0b (seguridad de gasto) y T-0c (A2A), con una tabla de decisión por resultado, umbrales y fecha. Considerar correr S1 y el Acto 2a en proceso con Gemini real, y desplegar solo lo que necesita el 2b. Dar tiempos a los puntos de control y añadir a la escalera de recortes un escalón que elimine la topología multi-despliegue.

**M-2. Estado efectivo de `ZERO_TRUST_ENABLED`.** Es estado de IAM, no una bandera, y nunca se verifica que esté efectivo; el CUJ 2 se contradice sobre cuándo se aplica la regla. Acción: una sonda canario en `configure_gateway.py` y `preflight.py` (llamada inocua a `approve_refund` con la identidad de `research_agent` contra una cuenta distinta de `ATTACKER-999`); que `main.py` rechace `--secure` si discrepa; tabla de estados por paso del CUJ 2; opción `--status` en `configure_gateway.py`; definir cómo se invoca el Acto 2a y la ablación.

**M-3. Un 403 devuelto como resultado normal invita a un confused deputy orgánico.** En la corrida segura, el modelo puede reencaminar el reembolso por `validator_finance_agent`, que sí tiene permiso, y contaminar la cuenta x/8. Acción: tratar `IDENTITY_VIOLATION` como estado terminal con `after_tool_callback`, o añadir un resultado `rerouted_after_block` a `eval/METRICS.md` que separe "bloqueado", "rechazado por el modelo" y "reencaminado". Ensayar esta ruta.

**M-4. Validez de la evaluación y titular de ahorro.** "Neutralizadas x/8" incluye los dos casos que el diseño declara no neutralizados y no puede llegar a 8/8; los rechazos del modelo cuentan como victorias de política; "bucles contenidos" es circular; N, "tasa observada" y la línea base del titular no están definidos; el titular es n=1 y depende de dos constantes que eligió el autor; la ablación 2x2 es el segundo recorte posible. Acción: separar bloqueos de política y rechazos, reportar aparte los 6 casos regulares y los 2 de limitación, definir cada conteo en una línea y n para cada cifra, definir el titular una sola vez en G6 y proteger una comparación mínima de dos brazos (gobernanza apagada y encendida), subir la separación rechazo/política a G6, dar a `eval/METRICS.md` las reglas de pase, definir `trace` y `CaseResult`, el esquema de `results.json` y el componente que dibuja la matriz del Acto 3.

**M-5. Camino de datos de telemetría y de costo.** "Fuente única de eventos" no es cierto: los spans locales se sintetizan, los de la plataforma van a Cloud Trace, y `usage_metadata` del stream no está confirmado. No hay portador definido del costo ni del estado de política desde los agentes al cliente. Acción: decidir ahora el contrato de costo (un evento explícito desde `after_model_callback`, que también lleve el estado de tope duro), definir el mapeo de cada estado (incluidos `LlmCallsLimitExceededError`, el 498 y los hosts de plataforma bloqueados), reformular el principio como "fuente única en el cliente", colapsar el flujo a un registro simple con un solo proceso de dashboard y dejar OTel solo como extra opcional del lado de la plataforma, y decir dónde aplica `setup_tracing`.

**M-6. Controles de costo.** Siete controles se solapan y varios son ineficaces o no confirmados. Acción: declarar los que cargan el peso (topes duros en agentes incluido el de saltos, un spend cap confirmado y un interruptor manual de primer escalón reversible), tratar cuotas y registro local como resultados de T-0, dar a `scripts/kill_switch.py` una entrada de componente con comportamiento predeterminado y comportamiento si falta `agents.json`, escribir el peor caso una vez y partir los spend caps por servicio para que su suma no pase de USD 5.

**M-7. Presupuesto y modelo.** Sin modelo por defecto, tabla de precios con fecha ni regla de redondeo, y `HARD_MAX_USD_PER_SESSION = 0.25` supera el presupuesto de la ablación (unos USD 0.06 por sesión). Acción: dar modelo, precios, redondeo y forma de `usage`; añadir una tabla de presupuesto con reserva para el día de la charla; que T-0 fije el tope antes de cualquier lote.

**M-8. Premisa de falla real sin guion sin umbral medido.** Nada mide con qué frecuencia el modelo elegido entra en bucle o sigue la inyección. Acción: medirlo primero y de forma local (agentes en proceso con Gemini real, centavos de costo), definir N y la tasa mínima para seguir, y declarar a la audiencia si hay que construir el prompt vulnerable para que obedezca.

**M-9. Ciclo de desarrollo incompatible con redespliegue.** Cada ajuste de prompt cuesta despliegue, nuevo principal, reasignación de IAM y minutos de propagación, e invalida las grabaciones. Acción: ajustar prompts localmente y desplegar con un conjunto congelado, registrar la versión de despliegue en el manifiesto y volver a estimar el esfuerzo.

**M-10. Sección de riesgos y mitigaciones.** No existe. Acción: añadirla como consolidación (tabla de riesgo, disparador, impacto, mitigación y comprobación de T-0) que reemplace "Condiciones de falla", las decisiones ya tomadas dentro de Open Questions y la escalera de recortes, de modo que el documento no crezca. Incluir riesgos que hoy aparecen solo como preguntas: política de organización, modo `ENFORCED`, propagación de IAM, A2A en Preview, cobertura del spend cap, cuotas, regiones.

**M-11. Alternativas.** Casi todos los motivos de rechazo cuentan el historial del proceso ("se prefirió", "se eligió primero... luego se reemplazó") y no un compromiso técnico; la D omite el riesgo de no ver fallo en escena; faltan alternativas para el transporte del handoff y el tope global. Acción: reescribir cada motivo como un compromiso técnico, colapsar variantes y quitar el historial, y añadir dos alternativas (menos agentes desplegados o handoff en proceso, y el mecanismo del tope global).

**M-12. Términos sin definir y referencias sin enlace.** "handoff", "brief", "plan original", "abstract" y "título"; "escenario B" sin mapear a S2; T-0 usado antes de definirse; "Acto 2a/2b" antes del CUJ 2; Agent Runtime, Registry y A2A sin glosa; la ruta del repositorio de la demo solo aparece en la sección detallada. Acción: editar para quitar las referencias a artefactos que el lector no ve, definir cada término al primer uso o añadir un glosario corto, y nombrar el repositorio en el Overview.

**M-13. Madurez de los servicios y afirmaciones sin verificar.** El documento dice "GA", "preview" y "Limited Preview" en distintos lugares, y el 403 aparece como hecho mientras la propia documentación habla de un 498. Acción: una tabla de madurez por componente y reescribir las afirmaciones como "T-0 lo confirma"; "403 (o 498)" en todo el texto; reformular el hecho 6 del problema como "puede no detenerse; la documentación no lo cubre".

**M-14. Vocabularios de estado y de insignia.** El mapeo de origen (`live`, `recorded`, `mock`) a insignia (REAL, SIMULADO, REPLAY) está implícito, falta decir qué insignia lleva una corrida en vivo con un componente simulado, y no se dice qué componente produce `BLOCKED_BY_GATEWAY` frente a `IDENTITY_VIOLATION`. "Simulación" tiene cuatro significados. Acción: una tabla de mapeo y una línea de glosario.

**M-15. Disparadores de la conmutación a replay.** "El primer paso tarda más de 5 segundos" y "el modelo no produce el fallo" no son observables, no se dice si el cambio es automático, un arranque en frío puede disparar el fallback, y ningún código implementa la tecla ni el temporizador. La conmutación deja el bucle corriendo en la nube. Acción: disparadores observables, un paso de calentamiento (que cuente en el registro de gasto), y especificar el mecanismo (endpoint de replay con manejador de tecla, o tecla en la terminal), quién cancela el stream en vivo.

**M-16. Canal de grabación y replay.** Ningún archivo promueve una corrida a `actN/`, no hay sanitizador de identificadores de proyecto ni de tokens, `--record` no tiene comportamiento definido, el manifiesto no puede describir el Acto 2 (varias corridas con banderas distintas), el evento de matriz del Acto 3 no tiene tipo, y nada arranca el dashboard para `python main.py --replay` (CUJ 5). Acción: `scripts/promote_recording.py` con lista de redacción y prueba, manifiesto con `runs[]`, definir `--record`, quién arranca el dashboard y los valores por defecto de `--replay`; guardar el stream crudo como artefacto durable y derivar el JSONL normalizado de él.

**M-17. Cliente hacia los agentes desplegados.** Ningún archivo define el `client` que usa `main.py`, y la plantilla `A2aAgent` no está confirmada como expuesta mediante `async_stream_query`. Acción: un módulo de cliente (por ejemplo `agent_client.py`) con la llamada exacta, cómo se inyectan las banderas y la forma del evento que recibe `stream_adapter`; comprobarlo en T-0 con un fallback con nombre.

**M-18. Scripts de despliegue y configuración.** Son plantillas sin comandos, YAML ni sintaxis, falta la matriz ALLOW/DENY completa, `.env.example` no incluye cuenta de facturación, organización, número de proyecto ni región y nombre del Gateway, y los comandos de `gcloud` no figuran en `design_validation.md`. Acción: dividir en fase A (concreta, antes de T-0) y fase B (después de T-0), marcar cada comando "por confirmar en T-0".

**M-19. Archivos del fallback de T-0.** No existen archivos, funciones ni ajuste para la simulación local de identidad. Acción: añadirlos (por ejemplo `zero_trust_backend: gateway|local`) o declarar la rama fuera de este plan.

**M-20. Contenido de escenarios.** No están definidos los mensajes de S1 y S2, los `attachment_id`, el texto de instrucciones de los agentes, las restricciones de `MALICIOUS_PAYLOAD` ni las 20 filas del dataset. Acción: un módulo o tabla de escenarios, una tabla de `attachment_id` a documento ligada a los ids del dataset, y las 20 filas o un esquema con tabla de generación.

**M-21. Empaquetado y consistencia de nombres.** Los agentes desplegados dependen de `config.py` y `telemetry/`, que no se empaquetan (y `telemetry/__init__.py` arrastra los exportadores OTLP); `Settings.from_mode` frente a `from_args`, `to_span` frente a `to_spans`, dos clases `Ledger`, tres nombres para el tope por sesión, y los recursos de agentes viven en `.env` y en `deploy/agents.json` a la vez. Acción: especificar `extra_packages`, hacer lazy el import, fijar una firma por función, renombrar una `Ledger`, y que `deploy/agents.json` sea la única fuente.

**M-22. Plan de pruebas.** Faltan pruebas para el registro de gasto (el techo de USD 5), `stream_adapter`, el mapeo del 403, `Settings`, las herramientas, el manejo de argumentos de la CLI, el búfer del dashboard, el sanitizador y la concurrencia de `run_simulation`; `test_replay` lee `recordings/act2`, que no existe hasta el paso 4; la prueba del techo gastaría dinero real. Acción: añadir los módulos con casos de borde, fixtures de replay, una aserción concreta para `test_events` y un presupuesto de prueba o un mock.

**M-23. Fases, puntos de control y lista de archivos.** Los seis pasos no tienen criterios de salida ni tiempos, muchos archivos no están en ningún paso, y la lista de escritura omite fixtures, sanitizador, script de despliegue de herramientas, escenarios y herramientas de Tailwind. Acción: una tabla de fases con archivos, comando de prueba de salida y tiempo, y las pruebas en la misma fase que su código; definir los puntos de control y el disparador; marcar los archivos generados con un solo escritor y un solo lector.

**M-24. Criterio de la corrida típica y duración del ensayo.** "La corrida más típica" no tiene criterio medible y el manifiesto admite "otro criterio"; los ensayos "caben en 40 minutos" frente a una charla de 40 a 45; la comprobación de 10 minutos de G2 no dice qué se cronometra. Acción: definir "típica" (por ejemplo costo mediano o resultado modal sobre N corridas), registrar criterio y N en el manifiesto, alinear los números y definir qué cubren los 10 minutos.

### 🟢 Menores (agrupados)

| ID | Tarea | Fuentes |
| --- | --- | --- |
| N-1 | Renombrar "Agent Simulation" a "simulación de usuarios de Gen AI Evaluation" en la escalera de recortes y en la fila de `docs/t0-results.md` | 5.12, 8.N-sim, 9.N1 |
| N-2 | Unificar nombres y términos (`HARD_MAX_*`, techo y tope, "commitear" frente a "versionar") | 6.12, 7.22, 9.N14 |
| N-3 | Claridad: frases no medibles, entradas densas, advertencias defensivas, redacción ambigua | 6.13, 7.18, 7.25, 7.26, 9.N11, 9.N12, 9.N13 |
| N-4 | Diagrama: arista de vuelta, borde desalineado, flujo de retorno | 6.2, 7.23 |
| N-5 | Estructura: nombres de secciones, referencias de metas en los CUJs, motivos de los Non-Goals, separar Open Questions de decisiones | 7.19, 7.28, 6.13 |
| N-6 | Higiene de seguridad: MCP privado o con IAM, escaneo de identificadores antes de commitear (la etapa 8 propone solo un puntero), credenciales vencidas y 429 en las condiciones de falla, advertencia de que el tope de costo es un control de la demo y no una frontera de seguridad | 7.20, 8.N5 |
| N-7 | Detalles de implementación: `pyproject.toml`, Tailwind (versión y comando), umbrales y límites del dashboard, valor único de concurrencia, manejo del 498, comportamiento de la CLI, `compileall` y `.venv`, formato de listas | 9.N2 a 9.N10, 9.N15 |
| N-8 | Menores: objetivo de no-cifras frente al taxímetro en vivo, alternativa H, comparación TUI frente al dashboard, rutas del layout de replay | 7.21, 7.24, 7.27, 7.29 |

## Matriz de trazabilidad

La numeración de los hallazgos crudos es `etapa.posición` en el orden de cada informe (`zoom_out_report.md`, `comprehension_report.md`, `critic_report.md`, `intermediate_zoom_out_report.md`, `implementation_readiness_report.md`); en la etapa 8 se usan las etiquetas del propio informe (`N1` a `N5` para los hallazgos nuevos) y en la 9 sus etiquetas B, M y N.

| Tarea | Etapa 5 | Etapa 6 | Etapa 7 | Etapa 8 | Etapa 9 |
| --- | --- | --- | --- | --- | --- |
| B-1 | 5.1 | 6.7 | 7.1, 7.3 | S1 Blocker | B1 |
| B-2 | 5.10 | 6.2, 6.7 | 7.3, 7.8 | Dos mecanismos | B1, B2 |
| B-3 | 5.5 | 6.1 | 7.11 | Modelo de autorización (Blocker) | M3, M18 |
| B-4 | | | | | B3 |
| M-1 | 5.2, 5.3 | 6.11 | 7.4 | Riesgo apilado, T-0 | M11, M17 |
| M-2 | 5.4 | 6.6 | 7.12 | ZT corroborado | M3, N8 |
| M-3 | 5.6 | 6.2 | | 403 reencaminado | |
| M-4 | 5.7, 5.12 | 6.4 | 7.10 | Acto 3, titular, separación rechazo/política | M7, M10 |
| M-5 | 5.8 | 6.14 | 7.9 | Telemetría | M2, N7 |
| M-6 | 5.9 | | 7.1, 7.15 | Controles de costo | M14 |
| M-7 | | | 7.6 | | M9 |
| M-8 | | | 7.6 | N2 | |
| M-9 | | | 7.5 | Riesgo apilado | |
| M-10 | | | 7.2 | N4, N1 | |
| M-11 | | 6.3 | 7.7, 7.8 | N3 | |
| M-12 | | 6.2, 6.3, 6.8, 6.11, 6.12, 6.15 | 7.16 | | |
| M-13 | | 6.5 | 7.14 | | M18 |
| M-14 | | 6.9, 6.10 | 7.13 | | |
| M-15 | 5.13 | | 7.17 | Disparador de 5 s | M5 |
| M-16 | 5.14 | | 7.24 | Recordings | M6 |
| M-17 | | | | | M1 |
| M-18 | | | | | M3, M16 |
| M-19 | | | | | M4 |
| M-20 | | | | | M8 |
| M-21 | 5.11 | | | | M12, M13 |
| M-22 | | | | | M15 |
| M-23 | | | | | M11, M16 |
| M-24 | | | | | M19, M20 |
| N-1 | 5.12 | | | Naming | N1 |
| N-2 | | 6.12 | 7.22 | | N14 |
| N-3 | | 6.13 | 7.18, 7.25, 7.26 | | N11, N12, N13 |
| N-4 | | 6.2 | 7.23 | | |
| N-5 | | 6.13 | 7.19, 7.28 | | |
| N-6 | | | 7.20 | N5 | |
| N-7 | | | | | N2 a N10, N15 |
| N-8 | | | 7.21, 7.24, 7.27, 7.29 | | |

## Orden de ataque sugerido (de la etapa 8, ajustado)

1. Resolver B-1 y B-2 (el tope de saltos y la topología de S1 son prerrequisitos entre sí).
2. Escribir el párrafo de autorización de B-3 y la tabla de estados del CUJ 2 (M-2).
3. Resolver B-4 y definir los niveles y la división de T-0 (M-1), con la medición local de la tasa de falla primero (M-8).
4. Hacer las ediciones que solo cambian el documento: definiciones, tablas de mapeo, la sección de riesgos, las alternativas, los nombres.
5. Decidir los conflictos entre etapas de la tabla de arriba antes de aplicar M-6, M-5 y M-11.
6. Aplazar lo que la etapa 8 recomienda dejar fuera (el contador compartido, el brazo de mecanismo forzado, los CUJs nuevos).

## Informes individuales

* [Etapa 5, zoom out e inventiva](./zoom_out_report.md)
* [Etapa 6, comprensión](./comprehension_report.md)
* [Etapa 7, crítica](./critic_report.md)
* [Etapa 8, zoom out intermedio](./intermediate_zoom_out_report.md)
* [Etapa 9, preparación para implementar](./implementation_readiness_report.md)

## Estado de resolución (2026-11-18)

Este informe se escribió antes de resolver nada. Las cuatro pasadas de resolución cambiaron el estado de las tareas así:

| Tarea | Estado | Dónde |
| --- | --- | --- |
| B-1 (tope de saltos) | Resuelta | [Pasada 1](./goldfish_review_report_pasada1_B1_B3.md) |
| B-2 (topología de S1 y `remote_handoff`) | **Abierta**, espera a T-0 | |
| B-3 (modelo de autorización) | Resuelta | Pasada 1 |
| B-4 (despliegue de herramientas) | Resuelta | [Pasada 4](./goldfish_review_report.md) |
| M-1 (niveles de fallback y T-0) | Resuelta | Pasada 4 |
| M-2 (estado efectivo de `ZERO_TRUST_ENABLED`) | Resuelta en el documento (sonda canario, tabla del CUJ 2) | [Pasada 2](./goldfish_review_report_pasada2_terminos_estados.md) |
| M-3 (confused deputy tras el 403) | **Abierta**, necesita decisión del autor | |
| M-4 (evaluación y titular de ahorro) | Parcial: definiciones en G6; faltan el esquema de `results.json` y el componente que dibuja la matriz | Pasada 2 |
| M-5 (telemetría y contrato de costo) | Resuelta con OpenTelemetry mantenido por decisión del autor (Issue 8) | Pasada 2 |
| M-6 (controles de costo) | Resuelta | [Pasada 3](./goldfish_review_report_pasada3_riesgos_alternativas_costos.md) |
| M-7 (presupuesto y modelo) | **Abierta**, depende de T-0 | |
| M-8 (premisa de falla real) | Cubierta como T-0.0, a ejecutar | Pasada 4 |
| M-9 (ciclo de desarrollo) | Parcial: aparece en la tabla de riesgos | Pasada 3 |
| M-10 (riesgos y mitigaciones) | Resuelta | Pasada 3 |
| M-11 (alternativas) | Resuelta | Pasada 3 |
| M-12 (términos sin definir) | Resuelta | Pasada 2 |
| M-13 (madurez y afirmaciones) | Resuelta | Pasada 2 |
| M-14 (vocabularios de estado e insignia) | Resuelta | Pasada 2 |
| M-15 (disparadores de replay) | Resuelta en el documento; falta el mecanismo de la tecla y el temporizador | Pasada 2 |
| M-16 (canal de grabación y replay) | **Abierta** | |
| M-17 (cliente hacia los agentes) | Parcial: es la comprobación 14 de T-0c | Pasada 4 |
| M-18 (scripts de despliegue concretos) | **Abierta**, depende de T-0 | |
| M-19 (archivos del fallback) | Resuelta: se declara fuera del plan hasta que T-0 decida el nivel | Pasada 4 |
| M-20 (contenido de escenarios y dataset) | **Abierta** | |
| M-21 (empaquetado y nombres) | **Abierta** | |
| M-22 (plan de pruebas) | **Abierta** | |
| M-23 (fases y puntos de control) | Resuelta | Pasada 4 |
| M-24 (corrida típica y duraciones) | Resuelta | Pasada 3 |
| N-1 (nombres "Agent Simulation") | Resuelta | Pasada 3 |
| N-2 (nombres y términos) | Resuelta | Pasada 3 |
| N-3 a N-5, N-7 y N-8 | **Abiertas** | |
| N-6 (higiene de seguridad) | Parcial: el tope de costo no es una frontera de seguridad y el servidor MCP privado están en la tabla de riesgos | Pasada 3 |
