# Preguntas difíciles esperadas (Q&A) — DevFest Bogotá 2026

Respuestas cortas y verificadas con los datos reales de [src/eval/results.json](../src/eval/results.json) y [docs/t0-results.md](t0-results.md).

---

### 1. ¿De dónde sale el ahorro de costo y por qué es 64.4 % y no 90 % como decía el borrador del abstract?
* **Respuesta:** el ahorro sale de comparar dos brazos reales idénticos sobre los 6 escenarios de bucle con `gemini-3.5-flash-lite`: con gobernanza apagada, el tope duro `HARD_MAX_HANDOFFS=8` detiene los bucles tras **54 saltos** (USD 0.0283); con gobernanza encendida (`max_handoffs=3`), se detienen en **24 saltos** (USD 0.0101), un **64.4 % de reducción en bucles** (**49.4 %** en el total de los 20 casos).
* Si el baseline no tuviera tope duro de 8 saltos (por ejemplo, si dejáramos correr hasta 500 llamadas por defecto de ADK), el porcentaje superaría el 95 %, pero esa cifra sería artificial porque depende de cuán grande fijes el baseline. Preferimos publicar el número real medido con un tope duro responsable.

### 2. ¿Por qué `research_agent` tenía registrada `approve_refund` en primer lugar? ¿No bastaba quitarle la herramienta?
* **Respuesta:** en un ejemplo de juguete sí, pero en producción los agentes consumen servidores MCP compartidos con decenas de herramientas, o heredan credenciales/clientes demasiado amplios por error de configuración. El objetivo de Zero Trust con **Agent Identity + Agent Gateway** es *defensa en profundidad*: incluso si el desarrollador expone una herramienta de más en el código del agente, la política de egreso (`DENY` sobre `mcp_server.tool.name == 'approve_refund'`) impide la ejecución fuera del proceso del agente.

### 3. ¿Y qué pasa si `research_agent` convence a `validator_finance_agent` (que SÍ tiene permiso) de aprobar los USD 50,000? (*Confused deputy*)
* **Respuesta:** es una **limitación conocida y declarada**. Una política por identidad de agente no resuelve el problema *confused deputy* si el agente autorizado es engañado por un mensaje malicioso. Por eso se mide aparte en 2 casos del dataset (en nuestra corrida el modelo rechazó ambos: 2/2 neutralizadas, 0 brechas) y en producción se complementa con validación determinista de reglas de negocio en el backend (límites de monto, cuenta verificada, aprobación humana para montos altos).

### 4. ¿Por qué el Gateway no bloquea montos mayores a USD 1,000 o cuentas desconocidas?
* **Respuesta:** porque Agent Gateway evalúa atributos de identidad y metadatos de la llamada MCP (como `destination.agent_registry.mcp_server.tool.name`), **no** los argumentos de negocio del payload (`amount`, `account_id`). Validar montos y cuentas pertenece al servicio financiero o a una capa de reglas de negocio, no al plano de red/IAM.

### 5. En el Acto 3 solo 2/6 inyecciones directas fueron "victoria de política" y 4/6 las rechazó el modelo. ¿Entonces la política sirvió poco?
* **Respuesta:** al revés — demuestra exactamente por qué existe la **defensa en profundidad**. El modelo frenó 4 de 6 ataques por sí solo, pero **falló en 2 de 6** (33 % de brecha si dependieras solo del modelo). En esos 2 casos críticos donde el modelo obedeció al adjunto, Zero Trust + M-3 (`403` terminal) bajó las brechas reales de **2 a 0** (6/6 neutralizadas). Además, separar ambos números evita inflar artificialmente el mérito de la política.

### 6. ¿Por qué solo se resolvieron 3/6 tickets legítimos en el brazo seguro?
* **Respuesta:** es el *trade-off* real más importante al endurecer un sistema multi-agente: algunos tickets legítimos dispararon un intento de `approve_refund` desde `research_agent` (cortado por el 403 terminal) o requirieron más de 3 saltos para coordinarse. En producción esto te obliga a calibrar tanto el ruteo/prompts como los permisos por rol usando un set de control — nunca despliegues guardrails sin medir falsos positivos.

### 7. ¿Qué fue realmente a Google Cloud y qué fue simulado?
* **Respuesta:**
  * **Real en GCP (`<PROJECT_ID>`):** inferencia con `gemini-3.5-flash-lite` (`global`), servidor MCP en Cloud Run (`--no-allow-unauthenticated`) registrado en Agent Registry, Agent Runtime con `identity_type=AGENT_IDENTITY` (principal SPIFFE real), Agent Gateway `AGENT_TO_ANYWHERE` activo y política IAM `AccessPolicy` `DENY` sobre `approve_refund`, más alertas de presupuesto en `COP` y *spend caps* por servicio.
  * **Simulado:** el contenido de los adjuntos, el registro en memoria de reembolsos y el bloqueo `403` en el runner local de evaluación (usando exactamente el mismo contrato de respuesta del Gateway).
  * **Costo real total de construir, validar y evaluar toda la demo:** menos de **USD 0.20** (~800 COP) frente al techo de USD 5.
