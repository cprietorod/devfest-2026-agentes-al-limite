# Recorrido por la consola de Google Cloud (3 minutos)

Proyecto: `<PROJECT_ID>` (número `<PROJECT_NUMBER>`). Base: `docs/t0-results.md` (2026-11-21).

**Antes de subir al escenario (obligatorio):**
1. Abrir la consola ya logueada en el proyecto, en una pestaña por pantalla, en este orden.
2. Verificar que cada recurso siga existiendo. Los nombres vienen de `docs/t0-results.md`, no de una revisión de hoy.
3. Tomar una captura de cada pantalla y guardarla en `presentation/assets/` como `gcp-identity.png`, `gcp-registry.png`, `gcp-gateway.png` y `gcp-logs.png`. Son el respaldo si no hay red.
4. Atajo en la consola: la barra de búsqueda superior encuentra cada producto por nombre. Las URL directas de abajo son de patrón conocido pero no las verifiqué; si una falla, use el buscador.

## Orden recomendado

| # | Pantalla | Cómo llegar | Qué señalar | Frase corta |
|---|---|---|---|---|
| 1 | IAM Access Policy `devfest26-zero-trust` | Terminal: `gcloud beta iam access-policies describe devfest26-zero-trust --location=global --project=<PROJECT_ID>` | `effect: DENY`, el principal de `research_agent`, la condición sobre `approve_refund` | "Aquí vive el guardia. Es una regla fuera del agente." |
| 2 | Agent Registry | Buscador: "Agent Registry". Terminal: `gcloud alpha agent-registry services list --location=global` | `devfest-tools-mcp` y sus dos herramientas | "El catálogo de qué herramientas existen." |
| 3 | Cloud Run `devfest-tools-mcp` | `https://console.cloud.google.com/run?project=<PROJECT_ID>`, región `us-central1` | Autenticación requerida (sin acceso público), URL del servicio | "Las herramientas, sin puerta abierta al mundo." |
| 4 | Agent Runtime (Agent Engine) | `https://console.cloud.google.com/vertex-ai/agents/agent-engines?project=<PROJECT_ID>` | `devfest26-t0a-probe` y su identidad | "Un agente con carnet propio." Aclarar que es el agente de prueba. |
| 5 | Agent Gateway `devfest26-egress-gw` | Buscador: "Agent Gateway", región `us-central1` | Estado activo, tipo de egress | "Todo tráfico del agente pasa por aquí." |
| 6 | Presupuestos | `https://console.cloud.google.com/billing/budgets` | Alerta `devfest-2026-agentops-cap`, 20,000 COP (unos 5 USD) | "Y un tope de gasto por si todo lo demás falla." |

## Qué decir en cada paso (una idea por pantalla)

1. **Access Policy:** "Esta regla dice: si la herramienta es `approve_refund` y quien pide es el investigador, niégalo. No depende del prompt."
2. **Registry:** "Registramos el servidor MCP para que el Gateway sepa qué herramienta es cuál."
3. **Cloud Run:** "Las herramientas corren aquí, privadas. Nadie sin identidad las llama."
4. **Agent Runtime:** "Cada agente desplegado recibe una identidad. Esa identidad es el carnet."
5. **Gateway:** "El guardia en la puerta. Evalúa la regla del paso uno."
6. **Presupuestos:** "Regla práctica: topes duros dentro del agente y topes de gasto en facturación."

## Límites que hay que decir en voz alta

- Cloud Logging sí tiene 403 reales del Gateway del 27 de noviembre (POST al servidor MCP). Cloud Trace y la evaluación siguen pendientes (T-0c).
- `--remote` ejecuta el agente desplegado (ver `docs/diagramas-implementacion.html`, sección 4), pero esa corrida no se ensayó en esta revisión. Presenta la consola como "la infraestructura desplegada el 27 de noviembre", y la corrida como REAL solo si la insignia lo dice.
- La consola muestra tres agentes desplegados (`devfest26-triage`, `-research`, `-validator-finance`). El Registry muestra `DevFest 2026 MCP Tools` con 0 tools.
- Sin acceso a la red, usar las capturas y los comandos `gcloud` ya probados.

## Si algo falla en vivo

- Consola lenta o sin red: mostrar la captura y seguir.
- Un recurso no aparece: decirlo ("este lo desplegamos en la prueba T-0a") y pasar al siguiente. No improvisar.
