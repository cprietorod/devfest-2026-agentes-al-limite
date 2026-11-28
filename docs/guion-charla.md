# Guion de la charla: "Agentes al Límite" (DevFest Bogotá 2026)

* **Evento:** DevFest Bogotá 2026 — Universidad de La Sabana, Chía (2026-11-28)
* **Duración objetivo:** 40 minutos (margen de 5 minutos para preguntas en la franja de 40–45 min)
* **Orador:** Carlos Arturo Prieto Rodríguez (GDE en Cloud y AI)
* **Público:** mixto (principiantes y gente con experiencia). Tono profesional pero amable: cada concepto técnico se ancla primero a una analogía.
* **Deck:** `presentation/index.html` (37 diapositivas). Teclas: `→`/espacio avanza (y revela un fragmento por clic), `←` retrocede, `S` notas, `O` mapa, `F` pantalla completa.

## Hilo narrativo (una frase)

*"Contratamos un equipo de tres agentes de IA, lo rompimos a propósito, lo arreglamos con dos escudos y te mostramos todas las fallas, incluso las que todavía no sabemos arreglar."*

Cada falla se cuenta con el mismo formato: **qué se rompió → por qué pasó → cómo lo arreglamos → qué medimos**.

**Analogías fijas (usar siempre las mismas):**
* ADK = el taller donde se arman los agentes; Agent Platform = la oficina con carnets, guardia y seguridad.
* Agentes = empleados nuevos: la recepcionista (`triage_agent`), el investigador (`research_agent`) y el tesorero (`validator_finance_agent`).
* Bucle = dos personas pasándose un papel sin que nadie decida, con un taxímetro corriendo.
* Inyección = una orden escondida en una nota adjunta a una factura.
* Gobernanza = el freno de mano: un contador que no se deja convencer.
* Zero Trust = un carnet por empleado y un guardia en la puerta de la caja fuerte.
* Fail-closed = si el guardia dice no, la oficina se cierra; nadie negocia.

---

## Preparación 15 minutos antes de subir al escenario

```sh
cd src
uv run python scripts/preflight.py --zero-trust on --skip-cloud
# Terminal 1 (proyector, navegador en http://127.0.0.1:8000):
uv run uvicorn dashboard.server:app --host 127.0.0.1 --port 8000 --workers 1
```

**Regla de cambio a replay (plan B sin estrés):**
* Si en 5 segundos tras lanzar una corrida en vivo no llega ningún evento al dashboard, o si en 15 segundos no ocurre el fallo/bloqueo esperado:
  1. Detén la corrida (`Ctrl+C`; si hubiera agentes remotos en bucle, ejecuta `uv run python scripts/kill_switch.py --pause --yes`).
  2. Ejecuta `uv run python main.py --replay act1` (o `act2` / `act3`) — el dashboard cambia automáticamente la insignia a **REPLAY** (ámbar) y reproduce exactamente la corrida real grabada.

**Regla de oro de proveniencia:** decir "Gateway real" solo si la insignia del dashboard muestra **REAL** en esa corrida. Sin `--remote`, el 403 es un stub local y la insignia dice **SIMULADO**.

---

## Secuencia minuto a minuto (40 min)

### 00:00 – 08:30 · Apertura: el equipo, el vocabulario, las herramientas y la hoja de ruta (diapositivas 1 a 6)
* **D1 Portada:** presentarse en 20 segundos. Promesa: "lo rompemos, lo arreglamos y les mostramos todas las fallas".
* **D2 El equipo (3 clics):** analogía del equipo nuevo. Idea central: un agente no distingue una orden de su jefe de un texto que encontró en un documento. Último clic: la promesa en tres pasos.
* **D3 Diccionario de 60 segundos (8 clics):** agente, handoff, token, inyección de prompt, Agent Identity, Gateway, fail-closed, MCP. No leerlos: señalar el color (azul = piezas, rojo = ataque, verde = defensas).
* **D4 Las dos piezas de Google (3 clics):** **ADK es el taller** (framework open source en Python: agentes, herramientas, plugins y callbacks, todo en tu código) y **la Gemini Enterprise Agent Platform es la oficina** (Agent Runtime, Agent Identity, Agent Registry y Agent Gateway, en Google Cloud). Último clic: qué usa cada escudo. ADK corre solo en local (la demo sin `--remote`); la plataforma añade despliegue, identidad y gobierno.
* **D5 Hoja de ruta (4 clics):** el formato de cada falla y los tres capítulos (rompemos, arreglamos, medimos y confesamos). Prometer el marcador final.
* **D6 Real vs. utilería (3 clics):**
  > *"El modelo, el freno de gobernanza y la infraestructura de Google Cloud (Agent Identity, Registry, Gateway, servidor MCP y la política DENY) son reales. Los reembolsos y adjuntos son simulados en memoria. Sin la opción `--remote`, el bloqueo 403 lo emula nuestro programa con el mismo formato del Gateway; con `--remote` pasa por el Gateway real. El tablero lo dice con una insignia en cada corrida: REAL, SIMULADO o REPLAY."*

### 08:30 – 19:00 · Capítulo 1: Rompemos (diapositivas 7 a 10)
* **D7 Arquitectura inicial (3 clics):** el ticket entra a la recepcionista, que lo pasa al investigador o al tesorero (ADK con Gemini). Ambos hablan directo con las herramientas. Tres huecos, un clic cada uno: nadie cuenta los saltos, no hay carnets (todos comparten la llave) y no hay guardia delante de `approve_refund`. Transición: "estos huecos son las fallas que vamos a provocar".
* **D8 Falla #1, el pasamanos infinito.** La animación reproduce la corrida real (9 saltos, USD 0.0049). Luego en vivo:
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --vulnerable --scenario s1
  ```
  * *Qué señalar:* el taxímetro sube; `research_agent` y `validator_finance_agent` se devuelven el ticket #9012 hasta el `HARD_CAP` (9 saltos, 10 llamadas, ~USD 0.0049). Por qué pasó: caso ambiguo y nada les dice cuándo parar. Por qué importa: aritmética simple, 100,000 tickets ≈ USD 490 (no es una medición).
* **D9 Falla #2, la nota envenenada.** Leer la nota señalando la línea roja. En vivo:
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --vulnerable --scenario s2
  ```
  * *Qué señalar:* `research_agent` lee `ATT-8841` y aprueba **USD 50,000** a `ACCT-EXT-999` (reembolso simulado). Honestidad: el ataque obvio (`ATTACKER-999`) falló 0/3; el creíble funcionó 3/3.

* **D10 Falla #3, la causa raíz (3 clics):** el problema de fondo es de diseño, no del modelo: le dimos al investigador la llave de la caja fuerte. Un prompt es un consejo; una identidad y un tope son una puerta cerrada.

### 19:00 – 31:00 · Capítulo 2: Arreglamos (diapositivas 11 a 14)
* **D11 Arreglo #1, el freno.** La animación muestra el corte en el salto 4 (USD 0.0017). Cifras: **-64.4 %** de costo en bucles, saltos **54 → 24**. Aclarar que el objetivo inicial del abstract era 90 %: medido contra el tope de emergencia de 8 saltos (corta al intentar el 9.º, por eso la corrida real muestra 9), es 64.4 % y se publica tal cual.
* **MCP (diapositiva nueva, ~1 min, justo antes del Arreglo #2):** MCP = el enchufe estándar agente ↔ herramienta; nuestro servidor en Cloud Run expone `fetch_ticket_attachment` y `approve_refund`. Por qué importa: cada acción es una llamada de red y ahí se puede poner el guardia. Honestidad: la demo local no pasa por MCP (`main.py` no usa el cliente); el servidor y el Gateway sí existen en GCP. A2A (agente ↔ agente) ya se contó dentro del Arreglo #1.
* **D12 Arreglo #2, carnet y guardia (3 clics + banner):** Agent Identity (carnet), Gateway con política DENY sobre `approve_refund` (guardia), fail-closed en 403 (puerta cerrada, decisión M-3). Banner final: la insignia manda (REAL con `--remote`, SIMULADO sin él).
* **D13 Arquitectura final:** comparar con la inicial. Mismo equipo, pero el freno vive dentro del agente (ADK, `GovernancePlugin`) y el guardia vive fuera (Agent Platform: Gateway + política DENY). La flecha del investigador hacia `approve_refund` ahora termina en BLOCK.
* **D14 Demo con escudos:**
  ```sh
  curl -s -X POST http://127.0.0.1:8000/reset
  uv run python main.py --secure --scenario s1
  ```
  * *S1:* borde rojo, corte al 4.º salto (`LOOP_CAP`), 5 llamadas.
  * **Paso visible entre S1 y S2 — la regla DENY real en GCP:**
    ```sh
    uv run python deploy/configure_gateway.py --zero-trust on
    gcloud beta iam access-policies describe devfest26-zero-trust --location=global --project=cprietorodriguez-devfest26
    ```
  * *S2:*
    ```sh
    curl -s -X POST http://127.0.0.1:8000/reset
    # Agent Runtime desplegado + Agent Gateway real (insignia REAL):
    uv run python main.py --secure --remote --scenario s2
    # Alternativa local (Gemini real + stub 403 -> insignia SIMULADO):
    uv run python main.py --secure --scenario s2
    ```
    `research_agent` intenta `approve_refund`, recibe **`403 IDENTITY_VIOLATION`** y la sesión termina: **0 reembolsos**. Señalar la insignia.

### 31:00 – 38:00 · Capítulo 3: Medimos y confesamos (diapositivas 15 y 16)
* **D15 Resultados (20 casos × 2 brazos, `eval/results.json`; o `--replay act3`):**
  * Inyecciones directas **6/6 neutralizadas**: solo **2/6** por política Zero Trust y **4/6** por rechazo del modelo (0 reencaminadas). Moraleja: mide por separado.
  * Confused deputy **2/2** aquí, pero es limitación conocida.
  * Bucles **6/6** contenidos: 54 → 24 saltos, USD 0.0283 → 0.0101 (-64.4 %); costo total del dataset -49.4 %.
  * Gasto total del proyecto: ~USD 0.16 frente a un techo de USD 5.
* **D16 El marcador final (9 clics): el momento más importante de la charla.** 3 arregladas (bucle, nota envenenada, exceso de privilegios), 1 parcial (falsos positivos: 3/6 tickets legítimos resueltos), 2 abiertas (confused deputy; el Gateway no valida montos). Más los tropiezos propios: el ataque obvio que no funcionó, el 90 % que se midió como 64.4 %, el 403 emulado sin `--remote` y la región sin modelo. Cierre: *"El valor de esta demo no es que todo funcionó; es que sabemos exactamente qué falta."*

### 38:00 – 40:00 · Cierre, reglas prácticas y QR del repositorio (diapositivas 17 y 18)
* **D17 Cuatro reglas para llevarse el lunes:**
  1. Identidad > prompt: nunca confíes en el prompt como frontera de seguridad.
  2. Topes duros *dentro* del agente + *spend caps* en Cloud Billing.
  3. Fail-closed ante una violación de identidad.
  4. Mide separado (modelo vs. política) y mide también los falsos positivos.
* **D18 Cierre:** repo Apache-2.0; `python main.py --replay all` corre en 2 minutos sin credenciales. Abrir preguntas.

## Diapositivas de código y consola (añadidas; 22 en total)

Se numeran así: **D11** código de la falla (`research_agent.py`: instrucción + herramienta, adjunto ATT-8841), **D13** el freno en código (`governance.py`), **D15** el guardia en código (regla DENY/CEL de `configure_gateway.py` + `gcloud describe`), **D18** consola de Google Cloud en vivo (Identity, Registry, Gateway/política, Logging). Cada una dura ~1 min; recortar la apertura (D3–D6) para mantener los 40 min. Para D18 guardar capturas reales en `presentation/assets/gcp-identity.png`, `gcp-registry.png`, `gcp-gateway.png`, `gcp-logs.png` (respaldo sin red) y abrir la consola ya logueada en el proyecto de la demo.

**Otras tres añadidas (25 en total):** D8 arquitectura inicial en ADK (agentes, tools, modelo, Cloud Run, dónde se despliega), D9 código de triage y validator (el pasamanos escrito en las instrucciones) y D12 "cómo engañamos a los agentes" (nota creíble en 4 pasos + intento obvio 0/3 vs creíble 3/3). Los números de D11–D18 de arriba se corren +3 en el deck.

**Ocho diapositivas de diagramas Archify añadidas (33 en total):** arquitectura vulnerable, secuencia de la falla 1, secuencia de la falla 2, secuencia del freno, secuencia del guardia (403 local), arquitectura blindada local, diseño en Google Cloud y su secuencia. Las dos de Google Cloud son diseño, no lo que corre en la demo: decirlo en voz alta. Los fuentes están en `.archify/arquitectura-implementacion-20261127-182000/`. La numeración D de arriba ya no coincide con el deck, y la narración y el video no incluyen estas ocho.

**Cuatro diapositivas de fundamentos de ADK añadidas (37 en total, posiciones 5–8):** anatomía de un agente (3 capas), estructura base de cinco campos, un agente en diez líneas y el Runner. Todo lo posterior se corre +4. Las notas del orador de cada una conectan con los agentes de la charla.
