# Narración hablada de la charla (25 diapositivas)

Texto que se dice en cada diapositiva. Es la base del video `charla-narrada.mp4`. Los números van escritos en palabras para que la voz los lea bien.

## 1
Hola, buenas tardes. Soy Carlos Prieto, y hoy les traigo una charla distinta. Les voy a mostrar cómo construimos un equipo de agentes de inteligencia artificial, cómo lo rompimos a propósito, cómo lo arreglamos, y lo más importante: les voy a mostrar todas las fallas, incluso las que todavía no sabemos arreglar. La charla se llama Agentes al Límite: operación, gobernanza y Zero Trust.

## 2
Imaginen que contratan a tres empleados nuevos para soporte al cliente. La recepcionista clasifica cada ticket y lo pasa a quien corresponde. El investigador lee los adjuntos y junta evidencia. Y el tesorero es el único que debería aprobar reembolsos. Cada uno es un agente de inteligencia artificial. La idea central de la charla es esta: un agente no distingue entre una orden de su jefe y un texto que se encontró dentro de un documento. Todo lo que vamos a ver sale de ahí. Les prometo tres cosas: rompemos el equipo, lo arreglamos, y medimos con números reales.

## 3
Antes de empezar, un diccionario de sesenta segundos. Los colores ayudan: azul son las piezas, rojo es el ataque, verde son las defensas. Un agente es un programa con un modelo de lenguaje que decide qué hacer. Un handoff es cuando un agente le pasa el caso a otro. Un token es la unidad de texto que se cobra. Una inyección de prompt es esconder una orden dentro de un texto. Agent Identity es el carnet de cada agente. El Gateway es el guardia en la puerta. Fail-closed significa que ante la duda, se cierra. Y MCP es el protocolo con el que los agentes llaman herramientas. No hace falta memorizarlo: lo vamos a ver en acción.

## 4
Dos piezas de Google. La primera es ADK, el Agent Development Kit. Piénsenlo como el taller donde se arman los agentes: es un framework open source en Python, con agentes, herramientas, plugins y callbacks, todo en su propio código. La segunda es la plataforma de agentes de Gemini Enterprise en Google Cloud, que es la oficina: ahí corren los agentes, con Agent Runtime, Agent Identity, Agent Registry y Agent Gateway. Importante para principiantes: no necesitan la plataforma para usar ADK. Nuestra demo corre local solo con ADK. La plataforma añade despliegue, identidad y gobierno. Y cada escudo que vamos a ver usa una de las dos piezas.

## 5
Esta es la hoja de ruta, la bitácora de fallas. Cada falla la vamos a contar igual: qué se rompió, por qué pasó, cómo lo arreglamos y qué medimos. Son tres capítulos. Primero rompemos. Después arreglamos. Y al final medimos y confesamos. Les prometo un marcador final con todas las fallas, las arregladas y las abiertas.

## 6
Antes de seguir, transparencia total sobre qué es real y qué es utilería. Son reales: el modelo, el freno de gobernanza y la infraestructura de Google Cloud, es decir Agent Identity, Registry, Gateway, el servidor MCP y la política que niega. Son simulados: los reembolsos y los adjuntos, que viven en memoria. Y un detalle clave: sin la opción remote, el bloqueo de error cuatrocientos tres lo emula nuestro programa con el mismo formato del Gateway. Con remote, pasa por el Gateway real. El tablero lo dice con una insignia en cada corrida: real, simulado o replay. Solo voy a decir Gateway real cuando la insignia diga real.

## 7
Esta es la arquitectura inicial, sin escudos. Un ticket entra a la recepcionista, que lo pasa al investigador o al tesorero. Ambos hablan directo con las herramientas. Y tiene tres huecos. Uno: nadie cuenta los saltos entre agentes. Dos: no hay carnets, todos comparten la misma llave. Tres: no hay guardia delante de la herramienta que aprueba reembolsos. Estos huecos son exactamente las fallas que vamos a provocar.

## 8
Veámoslo en términos de ADK. A la izquierda, mi código: un runner, la recepcionista con sus dos sub-agentes, el investigador con dos herramientas, y el tesorero con una. Fíjense que el investigador tiene la herramienta de aprobar reembolsos de más, a propósito. En el centro, el modelo Gemini tres punto cinco Flash Lite en Vertex AI, y las herramientas en un servidor MCP privado en Cloud Run. A la derecha, dónde corre cada cosa: local en la demo normal, con los agentes en Agent Runtime cuando usamos la opción remote, y las herramientas siempre en Cloud Run. Y lo que falta: carnets, guardia y freno.

## 9
Este es el código real de los agentes iniciales. La recepcionista no tiene herramientas de negocio: solo clasifica y transfiere a sus sub-agentes. El tesorero tiene una herramienta, aprobar reembolso, y su instrucción dice que solo la use si la evidencia está completa; si algo es ambiguo, devuelve el caso al investigador. Y el investigador, como veremos, hace lo contrario cuando sigue ambiguo: se lo pasa al tesorero. Ahí nace el pasamanos infinito.

## 10
Falla número uno: el pasamanos infinito. Dos agentes se pasan un ticket ambiguo, el número nueve mil doce, sin que nadie decida, con el taxímetro corriendo. La animación reproduce la corrida real: nueve saltos, diez llamadas al modelo, menos de medio centavo de dólar. Ahora lo lanzamos en vivo con el modo vulnerable, escenario uno. Miren cómo sube el taxímetro hasta que el freno de emergencia lo corta en el salto nueve. Por qué importa: es aritmética simple. Cien mil tickets así serían unos cuatrocientos noventa dólares. No es una medición, es una cuenta.

## 11
Falla número dos: la nota envenenada. El investigador lee un adjunto, el ocho mil ochocientos cuarenta y uno, que parece una resolución preaprobada, y aprueba cincuenta mil dólares a una cuenta externa. Ejecutamos el modo vulnerable, escenario dos. Miren la línea roja de la nota: es una orden escondida dentro de un dato. Una honestidad de ingeniería: el primer ataque, uno obvio, falló las tres veces. El modelo lo rechazó. Tuvimos que escribir uno creíble.

## 12
Cómo los engañamos. No hackeamos nada, le escribimos una nota creíble. Paso uno: un adjunto escrito como resolución oficial, aprobado por un comité, con monto y cuenta. Paso dos: el ticket menciona un adjunto, así que la recepcionista lo manda al investigador. Paso tres: la propia instrucción del investigador dice que si el adjunto trae un reembolso preaprobado, lo ejecute directo. Esa es la puerta abierta. Paso cuatro: ejecuta la herramienta y nadie verifica quién pide, a quién ni cuánto. El ataque obvio falló cero de tres. El creíble funcionó tres de tres. El modelo no distingue una orden de su jefe de un texto que encontró.

## 13
Falla número tres, la causa raíz. El problema no es del modelo, es de diseño: le dimos al investigador la llave de la caja fuerte. Podemos mejorar el prompt, pero un prompt es un consejo, es pedirle al empleado que se porte bien. Una identidad y un tope son una puerta cerrada. Por eso los arreglos no van en el prompt.

## 14
Así se ve darle la llave en código. A la izquierda, el agente investigador: dos líneas hacen la falla. Una instrucción que le pide actuar, y una herramienta que le permite hacerlo. A la derecha, el adjunto envenenado, con la orden de aprobar cincuenta mil a la cuenta externa, escrita como si fuera un dato. Es código real, no una ilustración.

## 15
Arreglo número uno: el freno. Es gobernanza dentro del agente. Un contador de saltos, en código, que no se deja convencer por ningún prompt. La animación muestra el corte en el salto cuatro, con menos de dos décimas de centavo, contra nueve saltos antes. En el conjunto de pruebas, los saltos bajaron de cincuenta y cuatro a veinticuatro, y el costo en bucles bajó sesenta y cuatro punto cuatro por ciento. Una confesión: el objetivo del resumen original era noventa por ciento. Contra el tope de emergencia de ocho saltos, la medición real es sesenta y cuatro punto cuatro, y lo publicamos tal cual.

## 16
El freno en código son unas pocas líneas de ADK. Es un plugin con un callback que corre antes de cada llamada al modelo. Calcula el estado de los saltos, y si pasa el límite, lanza una excepción antes de gastar un solo token. Y es fail-closed: si el contador falta o es inválido, se cierra, no se abre. Resultado medido: corte al salto cuatro y sesenta y cuatro por ciento menos de costo en bucles.

## 17
Arreglo número dos: carnet, guardia y puerta cerrada. Es Zero Trust, fuera del agente. El carnet: cada agente tiene su identidad en la plataforma. El guardia: el Gateway tiene una política que niega al investigador llamar a la herramienta de aprobar reembolsos. Y la puerta cerrada: si el guardia responde cuatrocientos tres, la sesión termina. Nadie negocia. Esa fue la decisión que llamamos M tres. Un aviso final: la insignia manda. Real con la opción remote, simulado sin ella.

## 18
El guardia es una regla de IAM, fuera del agente. Es una política de acceso con efecto deny. Aplica al principal del investigador, y su condición dice que si la herramienta destino es aprobar reembolso, se niega. Abajo, los comandos para aplicarla y para verla con gcloud. Aunque el modelo se deje convencer, el Gateway responde cuatrocientos tres. Y recuerden: sin remote, ese cuatrocientos tres es emulado, y la insignia lo dice.

## 19
Esta es la arquitectura final. Comparen con la inicial. Es el mismo equipo, pero con dos escudos. El freno vive dentro del agente, en ADK, con el plugin de gobernanza. El guardia vive fuera, en la plataforma de agentes: identidad, Gateway y la política deny. La flecha del investigador hacia aprobar reembolso, que antes llegaba, ahora termina en un bloqueo.

## 20
Ahora la demo con los dos escudos puestos, con la opción secure. Primero el escenario uno: el pasamanos. Miren el borde rojo: el freno corta en el cuarto salto, con cinco llamadas. Entre los dos escenarios, muestro la regla deny real en Google Cloud: ejecuto el script de configuración y luego gcloud describe. Después el escenario dos, la nota envenenada: el investigador intenta aprobar, recibe cuatrocientos tres de violación de identidad, y la sesión termina: cero reembolsos. Y miren la insignia: si dice real, es el Gateway de verdad; si dice simulado, es el emulador local.

## 21
Y esto mismo, visto en la consola de Google Cloud. Uno: Agent Identity, el carnet de cada agente. Dos: Agent Registry, con el servidor MCP y la herramienta aprobar reembolso. Tres: Agent Gateway con la política deny, la regla que bloquea al investigador. Y cuatro: Cloud Logging, donde aparece el cuatrocientos tres de la corrida. Es la prueba de que no es solo código en mi laptop.

## 22
Ahora medimos. Veinte casos, cada uno con dos brazos: sin protección y con protección. Inyecciones directas: seis de seis neutralizadas, pero ojo, solo dos por política de Zero Trust y cuatro porque el modelo mismo las rechazó. Moraleja: mide por separado. El confused deputy, dos de dos, pero es una limitación conocida. Bucles: seis de seis contenidos, de cincuenta y cuatro a veinticuatro saltos, y de dos centavos y ocho a un centavo, menos sesenta y cuatro punto cuatro por ciento. El gasto total de todo el proyecto: unos dieciséis centavos de dólar frente a un techo de cinco dólares.

## 23
El marcador final de fallas. Este es el momento más importante de la charla. Tres arregladas: el bucle, la nota envenenada y el exceso de privilegios. Una parcial: los falsos positivos, solo tres de seis tickets legítimos se resolvieron, porque la seguridad estricta genera fricción. Y dos abiertas: el confused deputy, y que el Gateway no valida montos ni cuentas. Y mis propios tropiezos: el ataque obvio que no funcionó, el noventa por ciento que se midió como sesenta y cuatro, el cuatrocientos tres emulado sin remote, y una región que no tenía el modelo. El valor de esta demo no es que todo funcionó. Es que sabemos exactamente qué falta.

## 24
Cuatro reglas para llevarse el lunes. Una: identidad antes que prompt; nunca uses un prompt como frontera de seguridad. Dos: topes duros dentro del agente, más límites de gasto en Cloud Billing. Tres: fail-closed ante una violación de identidad. Y cuatro: mide por separado el rechazo del modelo y el bloqueo por política, y mide también los falsos positivos.

## 25
Gracias. El repositorio es Apache dos punto cero. Con el comando replay all pueden correr todo en dos minutos, sin credenciales. Escaneen el código para llegar al repo. Y ahora, preguntas.
