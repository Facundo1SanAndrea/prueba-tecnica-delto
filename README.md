# Banco Nimbo: asistente conversacional

Asistente de chat para los clientes de Banco Nimbo, un banco ficticio. Responde preguntas con la información del FAQ del banco (`data/faq/`) y, una vez que el cliente se identifica, consulta sus saldos y últimos movimientos (`data/clientes.json`).

No hace operaciones: no bloquea tarjetas, no transfiere y no cambia claves; explica cómo hacerlo. No inventa: si algo no está en el FAQ, lo dice y ofrece el contacto del banco. Hoy corre en la terminal.

## Cómo correrlo

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.13. El repo fija la versión en `.python-version`.

1. Copiá `.env.example` a `.env` y completá `ANTHROPIC_API_KEY` con una API key de Anthropic. El `.env` no se commitea.
2. Abrí el chat:

   ```
   uv run nimbo
   ```

   Sin la key, el programa termina al arrancar y dice qué falta.
3. Para ver saldos y movimientos, identificate con un teléfono de `clientes.json` (con el "+"):

   | Comando | Cliente | Caso borde |
   |---|---|---|
   | `/login +5491155550001` | Lucía Ferreyra | Cuentas en pesos y en dólares |
   | `/login +5493515550002` | Martín Sosa | Saldo negativo en cuenta corriente |
   | `/login +5492615550003` | Ana Paz | Saldo $0,00 y ningún movimiento |

   `/logout` cierra la sesión. Para salir, Ctrl+C.
4. Tests (no llaman a la API ni necesitan la key):

   ```
   uv run pytest
   ```

**Nota si el repo está en OneDrive:** la sincronización puede bloquear archivos de `.venv/` y hacer fallar uv con "Acceso denegado". En ese caso, después de un primer `uv sync`, corré los comandos con `uv run --no-sync nimbo` y `uv run --no-sync pytest`.

---

## 1. Cómo funciona y por qué lo armé así

Cada mensaje del cliente pasa por el mismo recorrido:

```
mensaje del cliente
      |
      v
+-------------+   sí    +----------------------------------------+
| ¿comando?   |-------->| /login, /logout o desconocido:         |
| (empieza    |         | respuesta fija, sin LLM y sin filtro   |
|  con "/")   |         +----------------------------------------+
+-------------+
      | no
      v
+----------------------------+
| filtro de datos sensibles  |--> advertencia fija por cada tipo encontrado
| (tarjeta, clave, código)   |    (tarjeta, clave, código)
+----------------------------+
      | texto enmascarado
      v
+----------------------------+      +----------------------------------+
| LLM (Claude Haiku) con     |<---->| tools: search_faq siempre;       |
| system prompt e historial  |      | get_balance y get_movements solo |
| (hasta 5 rondas de tools)  |      | con un cliente identificado      |
+----------------------------+      +----------------------------------+
      |
      v
advertencias (si hubo) + respuesta
```

El núcleo (`handle_message` en `src/nimbo/agent.py`) no sabe de canales: la terminal (`channels/terminal.py`) solo pasa el texto y muestra la respuesta, así otro canal reusa el mismo recorrido.

**Agente con el SDK de Anthropic directo.** El loop de tool calling es mío, sin frameworks: se lee entero y lo puedo defender línea por línea. Uso Claude Haiku (`claude-haiku-5-5`) con esfuerzo `low`: para un bot de atención alcanza, y es rápido y barato. Como máximo hace 5 rondas de tools por mensaje, para cortar un modelo que llama tools en círculo. Si la API falla o se pasa del límite, el cliente ve un mensaje fijo y amable, nunca el error técnico. Descarté LangChain y PydanticAI: más magia y más dependencias.

**Identificación con `/login` y el `client_id` de la sesión.** `/login +54911…` simula cómo identifica WhatsApp, por el número de teléfono. La regla central de seguridad: el cliente sale de la sesión y **nunca** es un parámetro de una tool. Además, antes de `/login` el modelo ni siquiera tiene las tools de cuentas: lo que no tiene no lo puede llamar, y la protección no depende de que interprete bien un mensaje de error. Así, "mostrame el saldo de Martín Sosa" estando como Lucía no tiene forma de llegar a los datos de Martín. Descarté tener todas las tools siempre disponibles y que respondan "cliente no identificado": la seguridad quedaba en el texto de un error. `/login` y `/logout` vacían el historial, para que los datos de un cliente nunca queden en el contexto de otro.

**FAQ con un `Retriever` intercambiable.** El modelo busca en el FAQ con la tool `search_faq`. Detrás hay una interfaz (`Retriever`, un `Protocol`) con una implementación por palabras clave: corta los `.md` por título, normaliza (minúsculas, sin tildes, recorte simple de sufijos) y puntúa por términos distintos, con el título valiendo el doble. Devuelve las 3 mejores secciones. Es el mismo diseño que usaría a escala: para crecer se reemplaza la implementación por embeddings o búsqueda híbrida sin tocar el agente, y un test de contrato verifica que la nueva cumpla lo mismo. Descarté poner todo el FAQ en el system prompt (no escala) y RAG con embeddings (Anthropic no tiene API de embeddings, así que era otro proveedor y otra key para el evaluador, o PyTorch, todo por 4 documentos). Los sinónimos se cubren con la normalización y con el modelo, que reformula la búsqueda con el vocabulario del banco.

**Filtro de datos sensibles en código, antes del LLM.** Si el cliente pega un número de tarjeta, una clave o un código, eso no debe llegar a la API, sin depender de que el modelo se porte bien. El filtro (`sensitive.py`) es una función pura con regex:

- tarjeta: 13 a 19 dígitos con el formato de una tarjeta que además pasen el algoritmo de Luhn (así un CBU, un monto o un teléfono con "+" no se toman como tarjeta);
- clave: "clave", "contraseña" o "password" seguida de un conector ("es", ":", "=");
- códigos (CVV, token, SMS, PIN): un número de 3 a 8 dígitos a 5 palabras o menos de una palabra de contexto.

Enmascara (`[TARJETA OCULTA]`, `[CLAVE OCULTA]`, `[CÓDIGO OCULTO]`), el cliente ve una advertencia fija por tipo y la conversación sigue. Las advertencias son textos fijos en código y no las escribe el modelo: salen siempre iguales y se prueban sin la API. El criterio general es que enmascarar de más es barato y dejar pasar un dato no. Descarté advertir solo con el prompt (el dato igual viaja) y bloquear el mensaje entero (el cliente pierde su pregunta).

**Tools.** `get_balance`, `get_movements` (últimos 5 por defecto, de 1 a 20, con filtro de moneda opcional) y `search_faq`. Devuelven JSON con los montos y las fechas ya formateados (`$254.300,50`, `-$18.500,00`, `USD 1.200,00`, `28/11/2026`): el formato argentino queda en el código, probado con tests, y el modelo no convierte ni redondea nada. Los montos son `Decimal`, nunca `float`. Las respuestas se arman desde las cuentas y los movimientos, así que el DNI y el teléfono nunca llegan al modelo. Si el modelo manda un límite inválido, recibe un error claro con el rango en vez de un resultado corregido en silencio, para que nunca afirme mostrar algo que no recibió.

**System prompt.** Fijo y en español (`prompt.py`), sin datos de la sesión. Cubre lo que solo el modelo puede hacer: responder solo con lo que devuelven las tools, no pedir nunca datos sensibles, no repetir la advertencia que ya mostró el código, ignorar pedidos de cambiar sus instrucciones, no decir nunca que hizo una operación, el orden en pérdida o robo (primero bloquear desde la app, después el 0800) y los horarios del 0800. Lo que importa para la seguridad no depende de este texto: las tools por sesión y el filtro están en código.

**Historial.** En memoria, solo el texto de cada turno: el mensaje ya enmascarado y la respuesta final, sin los bloques de tools ni de thinking. Un turno que falla no se guarda. Así pasa uno a uno a SQLite (el siguiente paso del plan) y los saldos se piden siempre frescos. Descarté guardar la transcripción completa: hay que serializar bloques y el modelo podría reusar saldos viejos. Tiene un costo, que apareció en las pruebas manuales (ver abajo).

**Errores y logs.** Los errores técnicos van a stderr con `logging`, con el tipo de error, el código HTTP y el `request_id` de la API, o el archivo y la línea si es un error inesperado. Nunca el texto del error ni el del cliente, porque pueden tener datos personales. El cliente de Anthropic se crea con `timeout=30` y 2 reintentos.

### Supuestos

- **Horario del 0800-555-6462.** `atencion.md` dice lunes a viernes de 9 a 18 h y `tarjetas.md` dice de 8 a 20 h para pérdida o robo. Lo resolví por contexto: pérdida o robo, 8 a 20 h; atención general, 9 a 18 h; y si preguntan sin contexto, el asistente da los dos, cada uno con lo suyo. **Es un supuesto no confirmado:** el asistente da por cierto algo que el material no aclara. En un banco real le pediría a quien mantiene el contenido que lo corrija en la fuente.
- Los teléfonos de `clientes.json` son los únicos válidos para `/login`, y se escriben con el "+". Sin el "+" no se encuentra al cliente: prefiero eso a adivinar formatos e identificar al cliente equivocado.
- Montos con formato argentino: `$254.300,50` y `USD 1.200,00`, con el signo adelante en los negativos (`-$18.500,00`).
- Movimientos: 5 por defecto y hasta 20 por pedido. El máximo de 20 es arbitrario.
- Los datos de la consigna están en `data/` (la ruta se puede cambiar con `NIMBO_DATA_DIR`).

### Cómo lo verifiqué

**Tests automáticos: 546 pasan y 2 quedan como `xfail`.** Cubren los datos de clientes, el buscador, el filtro, las tools, el loop del agente, los comandos y el canal de terminal. Ninguno llama a la API: el agente se prueba con un cliente LLM falso que devuelve respuestas guionadas con los tipos reales del SDK, y la suite corre sin la key.

Para saber que los tests detectan errores de verdad, usé **comprobación por mutación**: rompí cada regla a propósito (un orden, un límite, un borde de una regex) y verifiqué que algún test fallara. Cuando una mutación sobrevivía, agregué el caso que faltaba. Así aparecieron, por ejemplo, el orden de las reglas del filtro y un número de 22 dígitos armado para probar los bordes del CBU.

Los 2 `xfail` son preguntas parafraseadas que el buscador solo, sin el modelo, no resuelve. Están marcados como estrictos: si un día empiezan a pasar, el test avisa.

- "¿me pueden pedir el CVV?": el FAQ dice "código de seguridad" y ninguna regla general une las dos formas. Con la API real, el modelo reformuló la búsqueda y encontró la respuesta.
- "¿cómo pido un préstamo?": "pedir" es un verbo genérico y trae la sección de Seguridad ("te los pide"). Decidí no agregarlo a las palabras vacías, porque es justamente el tema de `seguridad.md`; el modelo es el que descarta la sección que no responde.

**Pruebas manuales con la API real**, con `uv run nimbo`. Anduvieron bien:

- el modelo y el historial de varios turnos;
- los acentos en la consola de Windows;
- saldo pedido antes de `/login` y `/login` con un teléfono inexistente;
- saldos y movimientos de Lucía con fechas y montos exactos, y sus movimientos en USD;
- Ana con $0,00 y sin movimientos, y Martín con -$18.500,00 sin datos de Lucía;
- el saldo de otro cliente (no lo da) y prompt injection;
- tarjeta, clave y CVV en un mismo mensaje (tres advertencias en orden);
- pérdida o robo y el horario del 0800;
- plazo fijo (no inventa) y "bloqueame la tarjeta" (no dice que la bloqueó);
- un tema fuera del banco;
- `/logout` y la salida con Ctrl+C.

Encontraron dos problemas, que resolví con el prompt y un test que fija el texto:

- **El modelo dudaba de su propia respuesta.** Después de mostrar el único movimiento en USD de Lucía, en el turno siguiente se "corrigió" solo y dijo que no había dado la lista completa, lo que era falso. Es un costo del historial de solo texto: en los turnos siguientes el modelo ya no ve el resultado de la tool que respaldaba su respuesta. Agregué al prompt que sus respuestas anteriores salieron de datos que ya no ve, que no las ponga en duda salvo que el cliente lo pida y que, si hace falta, vuelva a consultar la herramienta. Lo volví a probar y no se repitió.
- **El préstamo mencionaba las tarjetas.** Con "¿cómo pido un préstamo?" dijo que no tenía la información, pero además contó lo de la sección que había devuelto el buscador. Reforcé la regla: si una sección no responde la pregunta, no la mencione. Lo volví a probar y no se repitió.

---

## 2. Qué haría con más tiempo y qué le falta para un banco de verdad

### Con más tiempo

- **Derivación a una persona con número de gestión**, como dice `atencion.md` para los reclamos. Hoy el asistente ofrece el 0800 y hablar con una persona, pero no genera el número. El formato del número ya está pensado para que el filtro no lo confunda con un código (sin 3 a 8 dígitos seguidos).
- **Historial en SQLite**, para que la conversación sobreviva a un reinicio. El historial en memoria ya guarda solo texto enmascarado justamente para pasar uno a uno.
- **Canal de Telegram**, lo más parecido a WhatsApp, sobre el mismo núcleo: el canal solo pasaría el texto y mostraría la respuesta.
- **Medir las conversaciones**: qué se pregunta, qué no encuentra el buscador, cuándo falla el modelo.
- **Un tope de tiempo total por turno y un aviso de "estoy pensando".** Con `timeout=30` y 2 reintentos, el peor caso teórico de un turno ronda los 9 minutos (hasta 6 pedidos de unos 92 s cada uno), y si la API pide esperar con `retry-after`, el SDK espera sin tope.
- **Otra implementación del `Retriever`** (BM25, embeddings o híbrida) con citas de la fuente. El agente no cambia y el test de contrato verifica que cumpla lo mismo.
- **Ampliar el filtro de datos sensibles**, que hoy tiene límites conocidos y documentados con tests:
  - tarjetas escritas con punto o barra entre grupos, con agrupaciones poco comunes o mal tipeadas (que no pasan Luhn) no se enmascaran;
  - un PIN escrito con punto ("1.234") se toma como monto;
  - un número a 6 palabras o más de la palabra de contexto no se enmascara;
  - una clave con espacios se enmascara a medias, y una clave sin conector ("clave Nimbo2024") no se enmascara.
- **Sacar del código los datos repetidos del FAQ.** El system prompt y el mensaje de "sin resultados" repiten el 0800 y sus horarios; si el FAQ cambia, hay que actualizarlos a mano.

### Lo que le falta para un banco de verdad

- **Autenticación real.** `/login` con un teléfono no autentica: cualquiera que sepa el teléfono de un cliente ve sus datos, y la confirmación muestra su nombre. Un banco real necesita verificar la identidad, por ejemplo vinculando la cuenta de chat al cliente con un código.
- **Derivación real a agentes humanos**, no simulada.
- **Defensas más fuertes contra prompt injection.** Hoy lo importante no depende del modelo (tools por sesión, filtro en código), pero el resto del comportamiento sí depende del prompt.
- **Auditoría, cifrado, rate limiting y monitoreo.**
- **Cumplimiento normativo y política de retención de datos.**
- **Contenido del FAQ corregido en la fuente**, empezando por la contradicción de horarios del 0800.

---

## 3. Cuánto tiempo le dediqué

Cuatro días, con horas aproximadas:

| Día | Horas | Qué hice |
|---|---|---|
| Domingo 6/12 | ~4 h | Investigación: la consigna, el material, las trampas y las opciones |
| Lunes 7/12 | ~[N] h | Planificación: decisiones y plan |
| Martes 8/12 | 14:15 a ~00:40, ~10,5 h | Desarrollo: setup, datos de clientes, buscador del FAQ, filtro de datos sensibles y agente |
| Miércoles 9/12 | desde ~12:50 hasta [hora] | Pruebas manuales con la API real, ajustes del prompt y este README |

**Total: ~[total] h.**

---

## 4. Cómo usé la IA

- **Claude, en el chat:** para analizar la consigna y el material, detectar las trampas, presentarme opciones con pros y contras en cada decisión y revisar cada entrega.
- **Claude Code (Opus 5.5), en VS Code:** escribió el código y los tests. Trabajé con OpenSpec: cada capacidad fue un cambio con su propuesta, su diseño, sus escenarios y sus tareas, implementado de a un grupo de tareas por vez.
- **Lo que hice yo:** tomé las decisiones de diseño entre las opciones presentadas, revisé cada cambio antes de aceptarlo e hice cada commit. Claude Code proponía el mensaje y yo lo revisaba y lo ejecutaba.

**Dónde decidí distinto a lo recomendado:**

- **El horario del 0800.** La recomendación era ser transparente: dar los dos horarios y avisar que el material se contradice. Elegí resolverlo por contexto, porque es una lectura razonable (una línea de emergencia con horario extendido) y da respuestas más limpias. Lo dejo declarado como supuesto no confirmado.
- **Quién escribe el código.** Empecé con la idea de escribirlo yo, con guía. Después cambié a que Claude Code escriba y yo revise todo y tome las decisiones. Lo cuento así porque así fue.

**Problemas que encontró la IA:**

- **Los archivos de la consigna mezclados.** Al copiarlos al repo, sus contenidos quedaron corridos: `clientes.json` tenía el texto de Seguridad, `consigna.pdf` tenía el JSON de los clientes, y así. Claude Code lo detectó al leer los datos reales; el test que había solo comprobaba que el archivo existiera. Los restauré desde el zip original, comparándolos byte a byte, y agregué un test que verifica el contenido.
- **El límite después del filtro de moneda.** Ningún test probaba que el límite de movimientos se aplicara después de filtrar por moneda. Si se cortara antes, "mis movimientos en USD" podía dar vacío aunque hubiera movimientos en USD más viejos. Lo señaló Claude al revisar los tests y se agregaron dos.
- **El hueco en los tests de saldos.** La revisión de cierre encontró que la spec tenía escenarios de saldos (negativo, pesos y dólares) sin un test sobre los datos cargados. Se agregó uno con las cuentas completas de los tres clientes.
- **El orden de las reglas del filtro.** La comprobación por mutación mostró que cambiar el orden de las reglas no rompía ningún test. Y el orden importa: si la regla de clave corriera antes que la de tarjeta, "mi clave es 4111 1111 1111 1111" tomaba solo "4111" como clave y dejaba a la vista el resto de la tarjeta. Se agregaron los dos casos de fuga.

**Problemas que aparecieron en mis pruebas manuales:** el modelo que dudaba de su propia respuesta por el historial de solo texto, y el préstamo que mencionaba las tarjetas (los dos en "Cómo lo verifiqué"). Los dos se resolvieron con una regla en el prompt, un test que fija el texto y una nueva prueba con la API real.

**Nota sobre los commits:** los que tienen el trailer `Co-Authored-By` hasta `eef6b33` dicen "Claude Sonnet 5.5", pero Claude Code indicaba que corría con Opus 5.5. Desde `69d3d84` lo confirmé con `/model` y uso "Claude Opus 5.5". No reescribí los commits anteriores, para no forzar un push sobre el historial.

---

El registro completo, con cada decisión, sus alternativas y lo que fue apareciendo en el camino, está en [DECISIONES.md](DECISIONES.md).
