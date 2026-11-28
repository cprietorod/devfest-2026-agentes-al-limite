# Validación del diseño contra la documentación en línea de ADK y GCP

*   **Fecha de consulta:** 2026-11-18
*   **Alcance:** los archivos y mecanismos de `design_draft.md` (Technical Plan y Detailed Implementation Plan).
*   **Método:** dos verificadores independientes leyeron la documentación en línea (ADK en `adk.dev` y el repositorio `google/adk-python`; GCP en `docs.cloud.google.com/gemini-enterprise-agent-platform/`). Las páginas largas se leyeron con un resumidor, así que las citas pueden estar parafraseadas. No se ejecutó ningún comando de GCP: **nada de esto sustituye la prueba empírica de T-0.**
*   **Versiones vigentes según la documentación:** `google-adk` 2.14.1 (2026-11-12, Python ≥3.11, así que 3.12 sirve) y `google-cloud-agentplatform` 2.0.1 o posterior.

Convención de veredictos: CONFIRMADO, PARCIAL (existe pero distinto al diseño), CONTRADICE y NO ENCONTRADO.

## 1. Resumen de lo que cambia el diseño

| # | Afirmación del plan | Veredicto | Corrección |
| :-- | :---- | :---- | :---- |
| 1 | `RunConfig(max_llm_calls)` como tope duro | CONFIRMADO | Valor por defecto 500; la variable `ADK_MAX_LLM_CALLS` lo sobrescribe; lanza `LlmCallsLimitExceededError`. `max_turns` no existe. Los comandos `adk deploy` no tienen `--max_llm_calls`: en agentes desplegados se fija por variable de entorno |
| 2 | Callbacks de ADK para costo y saltos | CONFIRMADO | Firmas verificadas. `usage_metadata` llega en `llm_response` dentro de `after_model_callback`. Para gobernanza transversal la documentación recomienda un `BasePlugin` registrado en `App` |
| 3 | Un bucle de transferencias lo detiene algo | PARCIAL | ADK no detecta ciclos. Los frena `max_llm_calls`. Para evitarlos están `disallow_transfer_to_parent` y `disallow_transfer_to_peers` |
| 4 | Handoff remoto entre agentes desplegados | PARCIAL | ADK: `RemoteA2aAgent` dentro de `sub_agents` (A2A estable en ADK 2.14.0). En Agent Runtime, publicar un agente por A2A está en **Preview** y usa otra plantilla (`A2aAgent` con `AgentCard` y `AgentExecutor`), no `to_a2a`. El destino debe registrarse en Agent Registry |
| 5 | Banderas y contador de saltos en el estado de sesión | CONTRADICE | El estado de sesión es local a cada servicio y **no cruza una llamada A2A**. Hay que viajar en `request_metadata` (`a2a_request_meta_provider`) y leerlo en el servidor desde `RunConfig.custom_metadata['a2a_metadata']` |
| 6 | Propagar `traceparent` W3C en los metadatos de la llamada | NO ENCONTRADO | No está documentado ni es automático |
| 7 | Telemetría con un `TracerProvider` instalado antes de ADK | CONFIRMADO | ADK no sobrescribe un proveedor existente. La vía documentada para añadir procesadores es `maybe_set_otel_providers([OTelHooks(span_processors=[...])])` |
| 8 | Exportador `opentelemetry-exporter-gcp-trace` | CONTRADICE | Está **deprecado** a favor de OTLP hacia `telemetry.googleapis.com`. Usar `opentelemetry-exporter-otlp-proto-grpc` y `opentelemetry-resourcedetector-gcp` |
| 9 | Spans de agentes desplegados llegan a Cloud Trace | PARCIAL | Hay que activarlo al desplegar con `GOOGLE_CLOUD_AGENT_ENGINE_ENABLE_TELEMETRY="true"` y variables `OTEL_*`, y habilitar la Telemetry API. Los floats se muestran como texto con 4 decimales; el atributo entero `demo.cost_usd_micros` queda justificado |
| 10 | Eventos del streaming traen llamadas y uso de tokens | PARCIAL | Un `Event` local trae `usage_metadata`. En la respuesta de un agente **desplegado**, la documentación solo lista `author`, `content` (partes `text`, `function_call`, `function_response`) e `id`. No está confirmado que traiga tokens |
| 11 | Cancelar la sesión detiene el trabajo en el servidor | NO ENCONTRADO | No hay cancelación de un stream en curso. Existe `cancel_query_job` para trabajos largos, asíncrono. Qué pasa al cerrar el cliente no está documentado. `streamQuery` dura como máximo 15 minutos |
| 12 | Agent Identity por agente desplegado | CONFIRMADO (GA) | Se activa con `identity_type=AGENT_IDENTITY` al crear (con `api_version="v1beta1"` en las páginas de identidad). Un redespliegue da un principal nuevo y **los permisos IAM no se heredan** |
| 13 | Agent Gateway bloquea el egreso a herramientas | CONFIRMADO (GA) | Egreso: bloquea todo salvo lo que una política conceda (`iap.resources.egressViaIAP`). Se vincula solo por SDK o REST (`agent_gateway_config`) y exige identidad de agente |
| 14 | El 403 por scope de `research_agent` | PARCIAL | Se logra con una política UAP con condición `mcp_server.tool.name` y efecto DENY, solo para **servidores MCP** registrados en Agent Registry. La respuesta documentada es 403 "Egress request is not authorized", pero otra página habla de un error 498 para llamadas de plataforma no permitidas. Verificar empíricamente |
| 15 | El Gateway hace tope de saltos, presupuesto o validación de monto | NO ENCONTRADO | No lo cubre. El presupuesto de tokens existe como diseño (`TokenBudgetPolicy`) pero está "coming soon" y no aplica a Agent Runtime. Los argumentos como el monto no son un atributo evaluable |
| 16 | Alternar `ZERO_TRUST_ENABLED` por corrida | NO ENCONTRADO | No hay interruptor por corrida. Un cambio de IAM tarda "unos minutos". Lo más cercano: modos `DRY_RUN` y `ENFORCED`, o añadir y quitar reglas. Cambiar el gateway vinculado archiva revisiones y no es reversible |
| 17 | Servicio de herramientas HTTP o MCP | PARCIAL | Para política por nombre de herramienta debe ser un servidor MCP. En Agent Registry solo Cloud Run puede exponerse como servidor MCP. Cloud Functions: no aparece |
| 18 | Agent Simulation como servicio | CONTRADICE | No existe con ese nombre. Hay User Simulation (ADK `ConversationScenario`) y, en GCP, la simulación es una función de Gen AI Evaluation (`client.evals`) que exige una versión del agente en Agent Registry. Environment Simulation es otra cosa (intercepta herramientas) |
| 19 | Presupuesto de USD 5 como tope | PARCIAL (corregido en la sección 5) | Una alerta de presupuesto solo notifica. Pero desde julio de 2026 los presupuestos admiten *spend caps* que sí bloquean el uso de un servicio en un proyecto (no destructivo; Gemini API, Agent Platform, Cloud Run y Cloud Run functions). El patrón con Pub/Sub que desvincula la facturación deshabilita todo el proyecto y sigue existiendo, pero ya no es la única opción de corte |
| 20 | Costo del modelo más barato | PARCIAL | Developer API: `gemini-2.5-flash-lite` a USD 0.10 de entrada y 0.40 de salida por millón. En la página de Agent Platform los Flash-Lite listados son `gemini-3.1-flash-lite` (USD 0.25 y 1.50) y `gemini-3.5-flash-lite` (USD 0.30 y 2.50). Los tokens de pensamiento se cobran como salida. Sin fecha visible en las páginas |
| 21 | Costo de desplegar | CONFIRMADO | Agent Compute USD 0.085 por vCPU-hora y Memory USD 0.009 por GiB-hora; el tiempo inactivo entre turnos no se cobra. El egreso por Agent Gateway se factura desde 2026-07-13 (USD 0.085 por cada 15,000 llamadas) |

## 2. Requisitos y riesgos que el plan no tenía

1.  **Política de organización.** La documentación pide apagar `constraints/iam.managed.disableAccessPolicyBindings` (activa por defecto en organizaciones nuevas). Si el proyecto está bajo una organización con administradores ajenos, esto puede impedirlo. El formato del principal también cambia según haya organización (`org-<ORG>`) o no (`proj-<NUM>`).
2.  **Gateway en modo enforcing corta las llamadas de la plataforma** (Sessions, aiplatform, logging, telemetry) salvo que se permitan por nombre de host exacto. Es la fuente probable de errores 498 y obliga a usar `DRY_RUN` mientras se construye la lista.
3.  **Regiones.** El Gateway no está disponible en `asia-east2`, `asia-northeast3` ni `asia-southeast2`. El agente y el gateway deben estar en la misma región.
4.  **Madurez.** A2A en Agent Runtime es Preview. Cloud Run con Gateway es Limited Preview. La integración del Gateway con Cloud Trace es Preview. `agentidentity.googleapis.com` figura como Preview.
5.  **Inconsistencia de la propia documentación.** Una página de despliegue usa `client.agent_engines.create` y otras usan `client.runtimes.create`; el espacio `vertexai.agent_engines` está en fase de deprecación y el SDK nuevo es `google-cloud-agentplatform`.
6.  **APIs a habilitar:** `aiplatform`, `agentidentity`, `agentregistry`, `networkservices`, `networksecurity`, `iap`, `iam`, `compute`, y opcionalmente `telemetry`, `cloudtrace`, `logging`.
7.  **Cuotas de Agent Runtime por proyecto y región:** 10 creaciones por minuto, 100 recursos como máximo, 90 consultas `streamQuery` por minuto y 60 `POST` de A2A por minuto. La evaluación con 3 o 4 casos en paralelo cabe; no más.

## 3. Correcciones aplicadas al borrador

Las correcciones que son hechos de la documentación se aplicaron en `design_draft.md`:
nombres (Agent Runtime, `reasoningEngines`), `ADK_MAX_LLM_CALLS`, `BasePlugin`, `request_metadata` en lugar de estado de sesión, servidor MCP, exportador OTLP, User Simulation en lugar de Agent Simulation, y las dependencias de `pyproject.toml`.

Las decisiones que cambian la arquitectura **no** se aplicaron y quedaron como preguntas abiertas:
cómo se alterna `ZERO_TRUST_ENABLED` en vivo, si el handoff remoto por A2A (Preview) es viable en el tiempo disponible, el efecto de la política de organización, y si se implementa o no el corte automático de facturación.

## 4. Lo que la documentación no puede responder (para T-0)

*   Que un bloqueo del Gateway sobre una herramienta MCP devuelva un 403 visible al agente, y no un 498.
*   Qué campos trae realmente el stream de un agente desplegado (¿hay `usage_metadata`?).
*   Si el trabajo del agente se detiene cuando el cliente cierra la conexión.
*   Cuánto tarda en propagarse un cambio de política en esta cuenta.
*   Si A2A entre agentes desplegados pasa por el Gateway y con qué política.
*   Cuál es el costo real de una sesión con el modelo elegido.

## 5. Topes de gasto: presupuestos y cuotas (consulta del 2026-11-18)

Consulta aparte, hecha a pedido del autor. Las páginas se leyeron con un resumidor y nada se probó en el proyecto.

*   **Un presupuesto de facturación no ajusta cuotas, pero un *spend cap* sí corta el uso.** Corrección a lo dicho antes. Un presupuesto normal solo notifica (correo o Pub/Sub). Los *spend caps* de Budgets (anunciados el 2026-07-28 como Public Preview; la página de documentación no indica el estado y una entrada relacionada del blog habla de disponibilidad general, por confirmar) bloquean el uso nuevo de **un servicio en un proyecto** cuando el gasto acumulado del mes llega al tope. Servicios elegibles: Gemini API, Gemini Enterprise Agent Platform (antes Vertex AI), Cloud Run y Cloud Run functions. Es no destructivo (no se borran recursos ni datos), usa costos brutos estimados a precio de lista, "no es instantáneo" (las solicitudes en curso terminan y se facturan; para los servicios de IA se activa "en minutos") y se levanta a mano con "Lift spend cap" (los servicios tardan hasta una hora en volver) o solo al inicio del siguiente mes. Un presupuesto cubre un proyecto y un servicio; el límite mínimo no se especifica; se recomienda fijarlo "ligeramente por debajo" del límite real. Requiere el permiso `billing.budgets.configureSpendCap` (rol Billing Account Administrator). La documentación no nombra Agent Runtime ni dice qué error ven los llamadores. Fuentes: [anuncio](https://cloud.google.com/blog/topics/cost-management/new-early-anomalies-and-spend-caps-on-google-cloud-budgets) y [documentación](https://docs.cloud.google.com/billing/docs/how-to/budgets-spend-caps).
*   **Facturación por umbral (correo recibido del autor).** Google informa que la cuenta de facturación pasa de ciclo mensual a facturación por umbral: se cobra al medio de pago cada vez que los costos acumulados llegan al umbral asignado y el día 1 de cada mes. El umbral lo asigna el sistema (el ejemplo de la documentación es USD 100 para cuentas nuevas), no se puede editar y sube solo; el cobro puede exceder el umbral y puede ocurrir varias veces por mes. **No es un tope de gasto**: cambia cuándo se cobra, no cuánto se puede gastar. Con USD 5 de gasto previsto, lo normal es un único cargo el día 1. Fuente: [tipo de cuenta y ciclo de cobro](https://docs.cloud.google.com/billing/docs/how-to/billing-cycle).
*   **Activar la facturación sube las cuotas**, no las baja: "When you enable billing for your project, the quota values increase for most services."
*   **Las cuotas sí se pueden bajar**, pero no por facturación. Tres vías: (1) consola, IAM y administración, Cuotas y límites del sistema, Editar, un valor menor al predeterminado (y para restablecer, el valor predeterminado; se filtra con "Has override: True"); (2) `gcloud quotas preferences` (beta); (3) un consumer override de Service Usage (`gcloud alpha services quota create`, o el recurso de Terraform `google_service_usage_consumer_quota_override`), que exige el permiso `serviceusage.quotas.update` y no puede dar más cuota que el valor predeterminado. La documentación no dice cuánto tarda en propagarse. No todos los servicios admiten reducciones.
*   **Para los modelos Gemini actuales no hay una cuota por proyecto que bajar.** La página de cuota compartida dinámica dice que no hay un límite de solicitudes por minuto por nivel, que los umbrales de tokens por minuto se fijan por organización según el nivel de uso y que el tráfico "isn't strictly capped". Una búsqueda sugiere que la documentación de IA generativa menciona un "consumer quota override" para controlar costos, pero esa frase no se encontró en la página que se abrió. **No está confirmado** que se pueda limitar el consumo de Gemini con una cuota en este proyecto.
*   **Las cuotas de Agent Runtime sí son candidatas** (consultas y `streamQuery` por minuto, llamadas A2A por minuto, sesiones y eventos por minuto), pero son límites de ritmo. Limitan cuántas invocaciones y saltos entre agentes caben por minuto, no las llamadas al modelo dentro de un mismo agente, y no son un tope acumulado en dólares.
*   **Conclusión:** una cuota puede reducir el daño por minuto de un bucle (gasto máximo por minuto aproximadamente igual al ritmo permitido por el costo de cada llamada), pero no sustituye al tope duro dentro de los agentes ni al corte de facturación. Para saber si el modelo elegido tiene una cuota editable, T-0 debe buscarlo en Cuotas y límites del sistema y probar un override.
