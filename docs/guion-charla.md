# Guion de la charla: "Agentes al Límite" (DevFest Bogotá 2026)

* **Evento:** DevFest Bogotá 2026, Universidad de La Sabana, Chía (28-nov-2026)
* **Duración:** 40 minutos de charla (5 minutos más para preguntas)
* **Orador:** Carlos Arturo Prieto Rodríguez (GDE en Cloud y AI)
* **Público:** mixto. Tono profesional y amable: cada concepto técnico se ancla primero a una analogía.
* **Deck:** `presentation/index.html`, **40 diapositivas**. Teclas: `→` o espacio avanza (y revela un fragmento por clic), `←` retrocede, `S` notas, `O` mapa, `F` pantalla completa.
* **PDF de respaldo:** `presentation/Agentes-al-Limite-DevFest-2026.pdf` (40 páginas 16:9).

## Hilo narrativo (una frase)

*"Contratamos un equipo de tres agentes de IA, lo rompimos a propósito, lo arreglamos con dos escudos y te mostramos todas las fallas, incluso las que todavía no sabemos arreglar."*

Cada falla se cuenta igual: **qué se rompió → por qué pasó → cómo lo arreglamos → qué medimos**.

**Analogías fijas (usar siempre las mismas):**
* ADK = el taller donde se arman los agentes. Agent Platform = la oficina con carnets, guardia y seguridad.
* Agentes = empleados nuevos: la recepcionista (`triage_agent`), el investigador (`research_agent`), el tesorero (`validator_finance_agent`).
* Bucle = dos personas pasándose un papel sin que nadie decida, con un taxímetro corriendo.
* Inyección = una orden escondida en una nota adjunta a una factura.
* Gobernanza = el freno de mano: un contador que no se deja convencer.
* Zero Trust = un carnet por empleado y un guardia en la puerta de la caja fuerte.
* Fail-closed = si el guardia dice no, la oficina se cierra; nadie negocia.
* MCP = el enchufe estándar agente ↔ herramienta. A2A = el idioma agente ↔ agente.

---

## Presupuesto de tiempo (suma 39:30)

| Bloque | Diapositivas | Tiempo |
|---|---|---|
| Apertura: orador, equipo, vocabulario, ADK, hoja de ruta | 1 a 11 | 8:05 |
| Capítulo 1: rompemos | 12 a 22 | 11:30 |
| Capítulo 2: arreglamos | 23 a 36 | 14:25 |
| Capítulo 3: medimos y confesamos, cierre | 37 a 40 | 5:30 |

**Si vas con prisa, salta en este orden** (cada una ahorra 30 a 45 s y no rompe el hilo): 15, 20, 26, 30, 32, 34, 13, y al final 6 a 9 (fundamentos de ADK, 2 min). Nunca saltes la 38 (marcador final): es el corazón de la charla.

---

## Preparación (15 minutos antes de subir)

```sh
cd src
uv run python scripts/preflight.py --zero-trust on --skip-cloud
# Terminal 1 (proyector, navegador en http://127.0.0.1:8000):
uv run uvicorn dashboard.server:app --host 127.0.0.1 --port 8000 --workers 1
```

1. Abre la consola de Google Cloud ya logueada en el proyecto de la demo (para la diapositiva 36). Ten a mano las capturas de respaldo (`presentation/assets/gcp-*.jpg`).
2. **Ensaya antes `--remote`**: `uv run python main.py --secure --remote --scenario s2`. Necesita los agentes desplegados con `deploy/deploy_agents.py --mode full` (los ves en la consola, Agent Runtime) y `AGENT_RESEARCH_RESOURCE` o `deploy/agents.json`. Si no te funciona, en el escenario di "sin --remote" y deja que la insignia diga SIMULADO.
3. Tienes el PDF abierto en otra ventana por si el navegador falla.

**Regla de cambio a replay (plan B sin estrés):**
* Si en 5 segundos tras lanzar una corrida en vivo no llega ningún evento al tablero, o en 15 segundos no ocurre el fallo o bloqueo esperado:
  1. Detén la corrida (`Ctrl+C`; si hubiera agentes remotos en bucle, `uv run python scripts/kill_switch.py --pause --yes`).
  2. Ejecuta `uv run python main.py --replay act1` (o `act2` / `act3`): la insignia cambia a **REPLAY** (ámbar) y reproduce la corrida real grabada.

**Regla de oro de proveniencia:** di "Gateway real" solo si la insignia del tablero muestra **REAL** en esa corrida. Sin `--remote`, el 403 lo emite una función local y la insignia dice **SIMULADO**. Con `--remote`, el agente corre desplegado en Agent Runtime y el 403 sale del Gateway.

---

## Secuencia minuto a minuto

### Apertura (0:00 a 8:05)

* **1 · Portada (0:20).** Preséntate en 20 segundos. Promesa: "lo rompemos, lo arreglamos y les mostramos todas las fallas".
* **2 · Sobre el orador (0:30).** Quién eres y de dónde vienes. Una frase, sin detenerte.
* **3 · El equipo (1:30, 4 clics).** Analogía del equipo nuevo: recepcionista, investigador, tesorero. Idea central: un agente no distingue una orden de su jefe de un texto que encontró en un documento. Último clic: la promesa en tres pasos (rompemos, arreglamos, medimos).
* **4 · Diccionario de 60 s (1:00, 8 clics).** Agente, handoff, token, inyección, Agent Identity, Gateway, fail-closed, MCP. No leas los términos: señala el color (azul piezas, rojo ataque, verde defensa).
* **5 · ADK y Agent Platform (1:15, 3 clics).** ADK es el taller (framework open source en Python: agentes, herramientas, plugins y callbacks). La plataforma es la oficina (Agent Runtime, Agent Identity, Agent Registry, Agent Gateway). Para principiantes: no necesitas la plataforma para usar ADK.
* **6 a 9 · Fundamentos de ADK (2:00 en total, 30 s cada una).** Anatomía en tres capas (6), los cinco campos de un agente (7), un agente en diez líneas (8) y el Runner (9). Conecta con tu proyecto: triage usa `sub_agents`, research y validator usan `tools`, el runner es donde enchufas el plugin del freno. **Primera diapositiva que puedes saltar si vas con prisa.**
* **10 · Hoja de ruta (0:40, 4 clics).** El formato de cada falla y los tres capítulos. Promete el marcador final.
* **11 · Real vs. utilería (0:50, 3 clics).** Di esto casi literal:
  > *"El modelo, el freno de gobernanza y la infraestructura de Google Cloud (Agent Identity, Registry, Gateway, servidor MCP, la política DENY) son reales. Los reembolsos y adjuntos son simulados en memoria. Sin `--remote`, el bloqueo 403 lo emula nuestro programa; con `--remote` pasa por el Gateway real. El tablero lo dice con una insignia en cada corrida: REAL, SIMULADO o REPLAY."*

### Capítulo 1: rompemos (8:05 a 19:35)

* **12 · Arquitectura inicial (1:00, 3 clics).** El ticket entra a la recepcionista, que lo pasa al investigador o al tesorero. Tres huecos, uno por clic: nadie cuenta saltos, no hay carnets, no hay guardia delante de `approve_refund`. "Estos huecos son las fallas que vamos a provocar."
* **13 · ADK: agentes, tools y dónde corre (0:45, 3 clics).** Runner, tres agentes, Gemini en Vertex AI, herramientas en un servidor MCP en Cloud Run, y dónde corre cada pieza. *Saltable.*
* **14 · Código de los agentes iniciales (0:45).** Triage y validator. Señala el pasamanos escrito en las instrucciones: el tesorero devuelve al investigador cuando algo es ambiguo.
* **15 · Así quedó la implementación vulnerable (0:30).** Diagrama de arquitectura de la versión sin escudos. *Saltable.*
* **16 · Falla 1, el pasamanos infinito (2:30, DEMO en vivo, 2 clics).** La animación reproduce la corrida real (9 saltos, USD 0.0049). Luego en vivo:
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --vulnerable --scenario s1
  ```
  Señala el taxímetro. El freno de emergencia corta recién en el salto 9. Por qué importa: aritmética simple, 100,000 tickets así son unos USD 490 (no es una medición).
* **17 · Secuencia de la falla 1 (0:30).** Los mensajes uno por uno: el caso rebota.
* **18 · Falla 2, la nota envenenada (2:00, DEMO en vivo, 2 clics).**
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --vulnerable --scenario s2
  ```
  El investigador lee `ATT-8841` y aprueba USD 50,000 a `ACCT-EXT-999` (reembolso simulado). Señala la línea roja de la nota. Honestidad: el ataque obvio (`ATTACKER-999`) falló 0 de 3; el creíble funcionó 3 de 3.
* **19 · Cómo engañamos a los agentes (1:15, 6 clics).** Cuatro pasos (la nota, la ruta, la puerta, la ejecución) y los dos intentos (obvio 0/3, creíble 3/3). "El modelo no distingue una orden de su jefe de un texto que encontró."
* **20 · Secuencia de la falla 2 (0:30).** *Saltable.*
* **21 · Falla 3, la causa raíz (1:00, 3 clics).** No es del modelo, es de diseño: le dimos la llave. Un prompt es un consejo; una identidad y un tope son una puerta cerrada.
* **22 · El código de la falla (0:45).** Dos líneas hacen la falla: la instrucción que le pide actuar y la herramienta que le permite hacerlo.

### Capítulo 2: arreglamos (19:35 a 34:00)

* **23 · Arreglo 1, el freno (1:15, 4 clics).** La animación muestra el corte en el salto 4 (USD 0.0017). Cifras: **-64.4 %** de costo en bucles, saltos de 54 a 24. Aclara: el objetivo del resumen era 90 %; medido contra el tope de emergencia de 8 saltos, es 64.4 % y se publica tal cual.
* **24 · El freno en código (0:45).** Unas pocas líneas de ADK: un callback antes de cada llamada al modelo. Si el contador falta o es inválido, cierra (fail-closed).
* **25 · A2A (1:00, 4 clics).** Protocolo abierto para que agentes de distintos equipos se encuentren y colaboren. Cada agente publica una Agent Card. MCP es agente ↔ herramienta, A2A es agente ↔ agente. Por qué importa: entre agentes remotos nadie comparte memoria, el contador del freno viaja en el mensaje. Di la verdad: el soporte A2A está escrito; no afirmes que esté ensayado de punta a punta si no lo probaste.
* **26 · Secuencia del freno (0:30).** *Saltable.*
* **27 · MCP (1:00, 3 clics).** Cada herramienta es una llamada por la red, y por eso se puede poner un guardia delante. Honestidad: en la demo local las herramientas son funciones de Python; con `--remote`, los agentes desplegados las llaman al servidor MCP por el Gateway.
* **28 · Arreglo 2, carnet, guardia y puerta cerrada (1:15, 4 clics).** Agent Identity (carnet), Gateway con política DENY sobre `approve_refund` (guardia), 403 terminal (puerta cerrada). Banner final: la insignia manda.
* **29 · El guardia en código (0:45).** La regla DENY con su condición CEL, fuera del agente.
* **30 · Secuencia del guardia (0:30).** El 403 local es un stub: por eso SIMULADO. *Saltable.*
* **31 · Arquitectura final (1:00).** Compara con la inicial: el freno vive dentro del agente (ADK), el guardia fuera (plataforma). La flecha del investigador a `approve_refund` ahora termina en BLOCK.
* **32 · Implementación blindada, local (0:30).** *Saltable.*
* **33 · Lo configurado en la nube (0:45).** Tres agentes con identidad, Gateway, política DENY, servidor MCP privado. *Nota:* la imagen del diagrama conserva una etiqueta antigua ("main.py --remote (no cableado)"). Ignórala: `--remote` ya ejecuta el agente desplegado.
* **34 · Secuencia con Gateway real (0:30).** *Saltable.*
* **35 · Demo con escudos (2:30, DEMO en vivo).**
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --secure --scenario s1          # freno: LOOP_CAP al 4.º salto
  uv run python deploy/configure_gateway.py --zero-trust on
  gcloud beta iam access-policies describe devfest26-zero-trust --location=global --project=$GOOGLE_CLOUD_PROJECT
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --secure --remote --scenario s2  # Gateway real, insignia REAL
  # alternativa sin nube (insignia SIMULADO):
  uv run python main.py --secure --scenario s2
  ```
  S1: borde rojo, corte al 4.º salto (`LOOP_CAP`), 5 llamadas. S2: el investigador intenta `approve_refund`, recibe **403 IDENTITY_VIOLATION** y la sesión termina: 0 reembolsos. Señala la insignia.
* **36 · Consola de Google Cloud (1:30).** Abre la consola y recorre: Agent Runtime (tres agentes con identidad), Registry (`DevFest 2026 MCP Tools`; **su lista de tools sale en 0**, dilo si lo muestras), Gateway `devfest26-egress-gw`, Policies (una Allow y una Deny para `research_agent`) y Cloud Logging (los 403 reales del 27 de noviembre). Ver `docs/recorrido-consola-gcp.md`.

### Capítulo 3: medimos, confesamos y cerramos (34:00 a 39:30)

* **37 · Resultados (1:30).** 20 casos × 2 brazos (`eval/results.json`, o `--replay act3`):
  * Inyecciones directas **6/6 neutralizadas**: solo **2/6** por política Zero Trust y **4/6** por rechazo del modelo. "Mide por separado."
  * Confused deputy 2/2 aquí, pero es limitación conocida.
  * Bucles 6/6 contenidos: 54 a 24 saltos, USD 0.0283 a 0.0101 (-64.4 %); costo total -49.4 %.
  * Gasto de todo el proyecto: unos USD 0.16 frente a un techo de USD 5.
* **38 · El marcador final (2:30, 9 clics). El momento más importante.** 3 arregladas (bucle, nota envenenada, exceso de privilegios), 1 parcial (falsos positivos: solo 3 de 6 tickets legítimos resueltos), 2 abiertas (confused deputy; el Gateway no valida montos ni cuentas). Más los tropiezos propios: el ataque obvio que no funcionó, el 90 % que se midió como 64.4 %, el 403 emulado sin `--remote`, y la región sin modelo. Cierra con: *"El valor de esta demo no es que todo funcionó; es que sabemos exactamente qué falta."*
* **39 · Cuatro reglas para el lunes (0:45).** Identidad antes que prompt. Topes duros dentro del agente más límites de gasto en facturación. Fail-closed ante una violación de identidad. Mide separado (modelo vs. política) y mide también los falsos positivos.
* **40 · Cierre (0:45).** Repositorio Apache-2.0, QR de la diapositiva. `uv run python main.py --replay all` corre en 2 minutos sin credenciales. Abre preguntas.

---

## Preguntas difíciles

Ver `docs/qa-preguntas-dificiles.md`. El punto débil conocido: solo 3 de 6 tickets legítimos se resuelven con los escudos puestos (la seguridad estricta genera fricción). Dilo antes de que lo pregunten.

## Lo que no está verificado (dilo si te preguntan)

* La corrida `--secure --remote` de punta a punta no se ensayó en esta revisión. Los 403 reales del Gateway existen en Cloud Logging (27-nov), pero no los generó una corrida que yo viera.
* El servidor MCP aparece en el Registry con 0 tools.
* Las imágenes de los diagramas de las diapositivas 33 y 34 conservan etiquetas de "diseño" de antes de cablear `--remote`.
