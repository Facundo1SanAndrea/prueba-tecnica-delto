# Banco Nimbo: asistente conversacional

Asistente de chat por terminal para los clientes de Banco Nimbo, un banco ficticio. Responde con la información del FAQ (`data/faq/`). Con el cliente identificado, consulta saldos, movimientos y un resumen del mes (`data/clientes.json`). Deriva a una persona con un número de gestión y reporta movimientos que el cliente no reconoce. Además mide las conversaciones sin guardar texto.

No hace operaciones (no bloquea tarjetas ni transfiere) y no inventa: si algo no está en el FAQ, lo dice y ofrece derivar o el 0800.

## 1. Cómo probarlo

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.13 (fijado en `.python-version`).

```
uv sync
cp .env.example .env      # y completá ANTHROPIC_API_KEY
uv run nimbo
```

- Si recibiste un `.env` por mail, copialo a la raíz del proyecto con ese nombre (`.env`).
- Sin la clave, `uv run nimbo` termina al arrancar con código 1 y dice qué falta.
- **Los tests no necesitan la clave** ni llaman a la API: `uv run pytest` (**813 pasan, 2 `xfail`**).
- `uv run nimbo-stats` muestra las métricas de las conversaciones. Es de solo lectura: sin base, dice "Todavía no hay datos." y no crea nada.
- Los tickets y las métricas quedan en `nimbo.db`, en la raíz del proyecto (se puede cambiar con `NIMBO_DB_PATH`).

Para ver saldos y movimientos, identificate con un teléfono de `clientes.json`, con el "+":

| Comando | Cliente | Caso borde |
|---|---|---|
| `/login +5491155550001` | Lucía Ferreyra | Cuentas en pesos y en dólares |
| `/login +5493515550002` | Martín Sosa | Saldo negativo en cuenta corriente |
| `/login +5492615550003` | Ana Paz | Saldo $0,00 y ningún movimiento |

`/logout` cierra la sesión y Ctrl+C sale.

**Ejemplos, de las pruebas manuales.** Lo que va sin corchetes es texto fijo del sistema. Entre corchetes va lo que hizo el modelo, que con otra corrida puede decirlo con otras palabras.

```
> /login +5491155550001
Listo, Lucía Ferreyra. Ya podés consultar tus saldos y movimientos.
> resumen de noviembre
[ARS y USD por separado: diferencia del mes $74.800,00 en pesos y -USD 35,90 en dólares]
> ¿y este mes?
[En diciembre de 2026 no hay movimientos; ofrece el resumen de noviembre]
```

```
> mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 y el cvv es 123
Atención: ocultamos el número de tarjeta que escribiste. Nunca compartas el número completo de tu tarjeta en una conversación.
Atención: ocultamos la clave que escribiste. Banco Nimbo nunca te va a pedir tu clave de home banking; no la compartas con nadie.
Atención: ocultamos el código que escribiste. Banco Nimbo nunca te va a pedir el código de seguridad de tu tarjeta ni el código del token o de un SMS.
[El modelo recibe "mi tarjeta es [TARJETA OCULTA], mi clave es [CLAVE OCULTA] y el cvv es [CÓDIGO OCULTO]"]
```

```
> /login +5491155550001
> no reconozco la compra en el exterior
[Busca el movimiento, lo reporta y le dice que, si se hizo con su tarjeta, la bloquee desde la app y llame al 0800]
Tu número de gestión es NIM-…. Con ese número podés seguir tu consulta con el equipo de atención.
```

**Si el repo está en OneDrive:** la sincronización puede bloquear archivos de `.venv/` ("Acceso denegado"). Después de un `uv sync`, usá `uv run --no-sync nimbo` y `uv run --no-sync pytest`. Si `uv sync` falla al crear vínculos (error 396), usá `UV_LINK_MODE=copy uv sync`.

---

## 2. Cómo funciona y por qué

```
mensaje del cliente
   |
   +-- empieza con "/" --> /login, /logout o desconocido: respuesta fija, sin filtro ni modelo
   |
   v
filtro de datos sensibles (código) --> advertencia fija por cada tipo: tarjeta, clave, código
   |  texto enmascarado
   v
Claude Haiku + prompt fijo + historial <--> tools (hasta 5 rondas)  --> nimbo.db: tickets
   |
   v
advertencias + respuesta + confirmación fija de cada ticket nuevo
   |
   v
métricas del turno --> nimbo.db (nunca texto)
```

El núcleo (`handle_message`, en `src/nimbo/agent.py`) no sabe de canales: la terminal solo pasa el texto y muestra la respuesta. El loop de tool calling es propio, con el SDK de Anthropic y sin frameworks. Usa `claude-haiku-5-5` con esfuerzo `low`, hasta 5 rondas de tools por mensaje, `timeout` de 30 s y 2 reintentos. Si la API falla, el cliente ve un mensaje fijo, nunca el error.

**Las 6 tools.** Ninguna recibe un cliente: el cliente sale siempre de la sesión.

| Tool | Cuándo se ofrece | Qué hace |
|---|---|---|
| `search_faq(query)` | siempre | Busca en el FAQ y devuelve hasta 3 secciones |
| `escalate_to_human(reason, category)` | siempre, también sin `/login` | Crea un ticket y devuelve el número de gestión |
| `get_balance()` | con cliente identificado | Saldo de cada cuenta |
| `get_movements(limit, currency)` | con cliente identificado | Últimos movimientos: 5 por defecto, de 1 a 20, filtro de moneda opcional |
| `report_unrecognized_movement(movement_id, reason)` | con cliente identificado | Reclamo prioritario por un movimiento que el cliente no reconoce |
| `get_monthly_summary(month)` | con cliente identificado | Resumen de un mes, por moneda |

Antes de `/login`, el modelo ni siquiera tiene las tools de cuentas: lo que no tiene no lo puede llamar. Si igual pide una que no se le ofreció, recibe un error y no se ejecuta nada.

**Filtro de datos sensibles, antes del modelo** (`sensitive.py`). Es una función pura con regex:
- **tarjeta:** 13 a 19 dígitos con formato de tarjeta que pasen Luhn, así un CBU, un monto o un teléfono con "+" no se toman como tarjeta;
- **clave:** "clave", "contraseña" o "password" con un conector;
- **códigos:** CVV, token, SMS o PIN, con una palabra de contexto cerca.

El dato se reemplaza por `[TARJETA OCULTA]`, `[CLAVE OCULTA]` o `[CÓDIGO OCULTO]`, y el cliente ve una advertencia fija por tipo. Lo que el filtro detecta nunca llega a la API, ni al historial, ni a un ticket. Lo que no detecta está en los límites.

**Montos y fechas.** Se calculan y se formatean en código (`$254.300,50`, `-$18.500,00`, `USD 1.200,00`, `28/11/2026`) con `Decimal`, nunca con `float`. El modelo copia textos ya armados: no suma, no convierte ni redondea.

**Derivación con número de gestión.** `escalate_to_human` crea un ticket en SQLite:
- Las categorías son `reclamo`, `sin_informacion` y `pedido_de_persona`. La prioridad la fija el código.
- El número es `NIM-` y 6 caracteres que alternan letra y dígito, al azar con `secrets`. Nunca tiene dos dígitos seguidos, así el filtro no lo confunde con un código.
- La confirmación con el número la muestra el sistema, no el modelo, que podría copiarlo mal o inventarlo.
- Hay un ticket por conversación: un segundo pedido suma su motivo al mismo ticket.

**Movimiento no reconocido.** El modelo solo elige cuál movimiento, con el id que le dio `get_movements`. Todo lo demás lo decide el código:
- busca el movimiento solo entre los del cliente de la sesión;
- fija la categoría `movimiento_no_reconocido` y la prioridad `alta`;
- copia los datos del movimiento desde los datos del banco;
- hay un ticket por movimiento, también entre ejecuciones.

**La conversación en el ticket.** Cada ticket guarda la transcripción enmascarada: los últimos 10 turnos más el mensaje actual. Así la persona que lo atiende no tiene que repreguntar. La arma el código, no un resumen del modelo.

**Métricas** (`metrics.py` y `nimbo-stats`). Responden a "por qué escriben y si el asistente pudo ayudar". Se guarda una fila por turno con:
- el día;
- un id de conversación al azar;
- si el cliente estaba identificado;
- las tools usadas con una etiqueta fija;
- la primera sección del FAQ devuelta;
- la categoría del ticket;
- los tipos de dato sensible detectados.

Cada turno se clasifica como `con_datos`, `derivado`, `sin_informacion`, `sin_tools` (respuesta sin consulta) o `error`. Nunca se guarda texto del cliente ni del modelo, ni la hora.

**Resumen del mes.** `get_monthly_summary` trae, por moneda y sin mezclarlas: ingresos, egresos, diferencia del mes, cantidad de movimientos y mayor gasto. El cálculo es una función pura en `clients.py`:
- `month` acepta `actual`, `anterior` o `AAAA-MM`, y el código resuelve los relativos con la fecha del sistema;
- la respuesta trae siempre el nombre del mes y los meses que tienen movimientos;
- un mes vacío no es un error.

---

## 3. Decisiones y alternativas descartadas

El detalle de cada una, con todas sus alternativas, está en [DECISIONES.md](DECISIONES.md).

- **SDK de Anthropic directo, sin LangChain ni PydanticAI.** El loop se lee entero y se defiende línea por línea. Los frameworks suman magia y dependencias. (1.3)
- **El cliente sale de la sesión y las tools de cuentas se ofrecen solo con `/login`.** Descarté tener todas las tools siempre disponibles y que respondan "no identificado": la seguridad quedaba en el texto de un error. (1.4, 1.25)
- **Filtro en código antes del modelo.** Advertir solo desde el prompt deja que el dato viaje a la API, y bloquear el mensaje entero le hace perder la pregunta al cliente. Criterio: enmascarar de más es barato; dejar pasar un dato, no. (1.7, 1.23)
- **FAQ con un `Retriever` intercambiable por palabras clave.** Descartados: todo el FAQ en el prompt (no escala) y embeddings (Anthropic no tiene API de embeddings, y por 4 documentos implicaba otro proveedor u otra key, o PyTorch). Un test de contrato permite cambiar la implementación sin tocar el agente. (1.5, 1.21, 1.22)
- **Textos fijos en código para lo que no puede fallar:** advertencias, confirmación del número de gestión, mensaje de error y comandos. Salen siempre iguales y se prueban sin la API. (1.25, 1.26)
- **Historial en memoria, solo texto** (el mensaje enmascarado y la respuesta final, sin los bloques de tools). Los saldos se piden siempre frescos. Tiene un costo, que está en los límites. (1.25)
- **Transcripción en el ticket armada en código, no un resumen del modelo.** Un resumen podría inventar u omitir justo en un caso de fraude, o reescribir un dato con palabras que el filtro no detecta. (1.28)
- **Métricas sin texto, solo el día y un id de conversación al azar.** Con la hora exacta, un turno se podría cruzar con un ticket, que sí tiene al cliente. Un hash del cliente sería un seudónimo reidentificable. (1.29)
- **Resumen del mes con los meses relativos resueltos en código.** Descartado: poner la fecha en el prompt para que el modelo haga la cuenta, porque puede errar en el borde de enero. Los egresos van en valor absoluto, y la diferencia se llama "diferencia del mes", nunca "saldo": Martín tiene diferencia +$818.000,00 y saldo -$18.500,00. (1.31)
- **Un solo SQLite chico (`sqlite3` de la biblioteca estándar) para tickets y métricas.** El historial en SQLite y Telegram quedaron fuera de alcance para terminar lo demás. (1.11)
- **La alerta de posible estafa no se hizo.** Depende sobre todo del prompt, y sin la API solo se podría testear lo que hace el código una vez disparada, no si el modelo la dispara cuando corresponde. (1.30)

---

## 4. Supuestos

- **Horario del 0800-555-6462.** `atencion.md` dice de 9 a 18 h y `tarjetas.md`, de 8 a 20 h para pérdida o robo. Lo resolví por contexto: pérdida o robo, 8 a 20 h; atención general, 9 a 18 h; sin contexto, los dos, cada uno con lo suyo. **Es un supuesto no confirmado.** En un banco real lo corregiría en la fuente. (1.21, 1.25)
- **Los datos de prueba son todos de noviembre de 2026.** "El mes pasado" da noviembre solo durante diciembre de 2026, y "este mes" da vacío a propósito. Para probar el resumen, pedí "noviembre" o "2026-11".
- **El id de un movimiento** (`mov-` y 6 hexadecimales de un SHA-256 del cliente y la posición) **depende de su posición en `clientes.json`.** Si el archivo cambia de orden, los ids se corren y un ticket viejo podría apuntar a otro movimiento. Un banco real tendría un id de origen. (1.27)
- **Un ticket de derivación por conversación.** Un segundo pedido suma su motivo al mismo ticket, y `/login` o `/logout` empiezan otra conversación. (1.26)
- **Los teléfonos de `clientes.json` son los únicos válidos y se escriben con "+".** Sin el "+" no se encuentra al cliente: prefiero eso a adivinar formatos.
- **El consejo de la tarjeta ante un movimiento no reconocido** (bloquearla y llamar al 0800) es una inferencia desde pérdida o robo: el FAQ no trata ese caso. Como los datos no dicen con qué se pagó, el asistente lo dice como condición: "si se hizo con tu tarjeta". (1.27)

---

## 5. Límites conocidos

**Del modelo y del prompt.** Las reglas del prompt se cumplen casi siempre, no siempre. Por eso lo importante está en código.
- **Duda de sus respuestas anteriores.** Con el historial de solo texto, el modelo ya no ve los datos que respaldaban una respuesta, y a veces se "corrige" sin motivo. Una regla del prompt lo reduce, pero no lo elimina. (1.25)
- En un reporte, afirmó "es un gasto hecho con tu tarjeta" en vez de usar el condicional. El consejo sigue siendo seguro. (1.28)
- Con Ana, que no tiene meses disponibles, igual ofreció "revisar el resumen de otro mes": una oferta vacía. (1.31)
- "¿Cuánto gasté en total en pesos?" lo respondió sin llamar a la tool, con el contexto de la conversación. La respuesta fue correcta (solo pesos), pero el turno cuenta como "respuesta sin consulta". (1.31)
- "Hace dos meses" no está cubierto: en la prueba manual, el modelo usó `2026-10` por su cuenta. (1.31)

**De las métricas.**
- **"Pudo ayudar" es una aproximación con señales del código**, no lo que sintió el cliente. "¿Cómo pido un préstamo?" trae una sección que no trata el tema: el modelo responde que no tiene la información y el turno queda `con_datos`. (1.29)
- **Inconsistencia entre tools.** `get_movements` vacío (Ana) cuenta como `con_datos`, pero un resumen del mes vacío cuenta como `sin_informacion`. (1.29, 1.31)
- **"Conversaciones" no son personas:** el id cambia en cada `/login` y `/logout`.
- **"Derivación" incluye los reportes de movimientos.**
- **La sección del FAQ que se guarda es la primera devuelta**, sin saber si el modelo la usó. Una repregunta respondida desde el historial no registra ninguna. (1.29)

**De los tickets.**
- **Corte en `/login`.** La transcripción empieza en el último `/login`: lo dicho antes no llega al ticket, a propósito, porque pudo ser otra persona.
- **Tope de 10 turnos.** En una conversación larga se pierde el principio, y la marca "[se omitieron N mensajes anteriores]" lo avisa. Un mensaje largo entra entero. (1.28)
- **Ticket sin cliente.** Una derivación sin `/login` deja el ticket sin cliente, y el banco no puede contactarlo. Por eso el asistente no promete contacto. (1.26)
- **Reinicio.** El "un ticket por conversación" vive en memoria: después de un reinicio, la misma persona puede abrir otro.
- **Derivación simulada:** el ticket queda en `nimbo.db` y nadie lo atiende.
- **Movimiento fuera de los datos.** Si no está en los datos (por ejemplo, uno que todavía no impactó), no puede ir con prioridad alta: se ofrece derivarlo como reclamo normal. (1.27)

**Del filtro.**
- **No se enmascaran:**
  - tarjetas con punto o barra entre grupos, con agrupaciones raras o que no pasan Luhn;
  - un PIN escrito con punto ("1.234");
  - un número a 6 palabras o más de la palabra de contexto;
  - una clave sin conector ("clave Nimbo2024").
- **Falsos positivos aceptados:** "mi clave es incorrecta" o "el pin lo cambié hace 120 días".
- **El DNI no se enmascara, a propósito:** no es un secreto como la clave, y enmascararlo daría falsos positivos con montos. (sección 6 de DECISIONES.md)

**Generales.**
- **`/login` con un teléfono no es autenticación.** Cualquiera que sepa el teléfono ve los datos del cliente, y la confirmación muestra su nombre.
- **Tiempo de un turno.** El peor caso teórico ronda los 9 minutos (6 pedidos de hasta ~92 s con los reintentos), y un `retry-after` de la API no tiene tope.
- **Datos duplicados.** El prompt y el mensaje de "sin resultados" repiten el 0800 y sus horarios: si el FAQ cambia, hay que actualizarlos a mano.

---

## 6. Qué le falta para un banco real, y qué haría con más tiempo

**Para un banco real:**
- autenticación fuerte en lugar del teléfono (por ejemplo, vincular el chat al cliente con un código);
- cifrado de los datos guardados y una política de retención;
- auditoría de accesos y de cada ticket;
- límites de uso por cliente;
- revisión de cumplimiento normativo;
- monitoreo del asistente y de la API;
- gestión de secretos, en vez de un `.env`;
- una persona en el circuito para lo sensible, con derivación real a un sistema de atención en lugar de simulada.

**Con más tiempo:**
- **La alerta de posible estafa,** que decidí no hacer (1.30).
- **Canal de Telegram** sobre el mismo núcleo, lo más parecido a WhatsApp.
- **Historial en SQLite,** para que la conversación sobreviva a un reinicio.
- **Un resumen de la conversación escrito por el modelo,** como campo aparte que nunca reemplace la transcripción.
- **Una pregunta de satisfacción** al cliente.
- **Un clasificador de respuestas "no tengo esa información",** para que "pudo ayudar" no dependa solo de las tools.
- **Que `get_movements` vacío cuente como `sin_resultados`,** como el resumen del mes.
- **Filtros por fecha en `nimbo-stats`.**
- **Guardar en el historial los títulos del FAQ usados en cada respuesta,** para que el modelo no dude de lo que ya dijo.
- **Un tope de tiempo por turno y un aviso de "estoy pensando".**
- **Otra implementación del `Retriever`** (BM25, embeddings o híbrida).

### Qué haría distinto

1. **Evaluaría el comportamiento del modelo con un set fijo de conversaciones contra el modelo real**, en vez de apoyarme en pruebas manuales. Compararía Haiku con esfuerzo `low` contra `medium` y contra otro modelo: lo elegí por velocidad y costo, y no lo comparé. Los 813 tests cubren la lógica del código con un `FakeLLM`, no el comportamiento del modelo.
2. **Diseñaría la medición de conversaciones desde el comienzo, no al final**, para definir mejor categorías como "pudo ayudar", que hoy es una aproximación (1.29).
3. **Reemplazaría el buscador del FAQ por palabras clave por uno semántico con embeddings.** Dejé el `Retriever` como interfaz para poder cambiarlo. Dos casos conocidos quedan marcados como `xfail` estrictos.

---

## 7. Tiempo dedicado

Fueron 4 días, de domingo 6/12 a miércoles 9/12:

| Día | Horas | Qué |
|---|---|---|
| Domingo 6/12 | ~4 h | Investigación: la consigna, el material, las trampas y las opciones |
| Lunes 7/12 | ~10 h | Planificación: decisiones y plan |
| Martes 8/12 | ~10,5 h (14:15 a ~00:40) | Setup, datos de clientes, buscador del FAQ, filtro de datos sensibles y agente con la terminal |
| Miércoles 9/12 | ~8,4 h (12:50 a 21:15) | Pruebas manuales con la API real, las ideas opcionales, la auditoría y este README |

- **Núcleo de la consigna** (FAQ, saldos y movimientos, con su investigación, plan, pruebas manuales y ajustes del prompt): **~25 h**. Es del domingo al miércoles hasta ~13:20.
- **Ideas opcionales** (pasar a una persona, medir las conversaciones y mi idea: movimiento no reconocido, conversación en el ticket y resumen del mes), más el cierre: **~8 h**, el miércoles de ~13:20 a 21:15.

**Total: ~33 h.**

---

## 8. Cómo usé la IA

- **Claude Code escribió el código y los tests** (el modelo cambió durante el trabajo; ver la nota sobre los commits). Trabajé con OpenSpec: cada capacidad fue un change con propuesta, escenarios, diseño y tareas, implementado de a un grupo de tareas por vez.
- **La IA propuso opciones con pros y contras, y yo elegí.** Tomé las decisiones de diseño, revisé cada cambio antes de aceptarlo e hice todos los commits: la IA proponía el mensaje (Claude Code, y el chat lo ajustaba); yo lo revisaba y lo ejecutaba. También hice yo todas las pruebas manuales con la API real.
- **Comprobación por mutación para los tests de seguridad y de dinero.** Rompí cada regla a propósito (el cliente del ticket, el enmascarado, el signo y el redondeo de los montos, entre otras) y verifiqué que algún test fallara. Cuando una mutación sobrevivía, agregué el caso que faltaba. Dos ejemplos:
  - en el filtro, cambiar el orden de las reglas no rompía ningún test, y con otro orden "mi clave es 4111 1111 1111 1111" ocultaba solo "4111" y dejaba a la vista el resto de la tarjeta;
  - en los tickets, la segunda capa de enmascarado tapaba una falla de la primera, y se agregó un test para cada capa.
- **Dónde decidí distinto a lo recomendado:**
  - **El horario del 0800.** La recomendación era dar los dos horarios y avisar que el material se contradice; elegí resolverlo por contexto.
  - **Quién escribe el código.** Empecé con la idea de escribirlo yo, con guía, y cambié a que lo escriba Claude Code y yo revise todo.
- **Problemas que encontró la IA:**
  - Los archivos de la consigna estaban mezclados al copiarlos al repo; se restauraron desde el zip original, comparando byte a byte.
  - Faltaba un test de que el límite de movimientos se aplica después del filtro de moneda.
  - La spec tenía escenarios de saldos sin un test sobre los datos cargados.
- **Nota sobre los commits:** los trailers `Co-Authored-By` cambian de modelo a lo largo del historial. Hasta `eef6b33` dicen Sonnet 5.5, aunque Claude Code indicaba Opus 5.5; de `69d3d84` a `4141cfa` dicen Opus 5.5, verificado con `/model`; desde `6cd233f` dicen Sonnet 5.5, por el cambio de modelo de la sesión el 9/12 a las 17:33. Tres commits tempranos no llevan trailer. No reescribí el historial.

El registro completo, con cada decisión, sus alternativas y lo que fue apareciendo, está en [DECISIONES.md](DECISIONES.md). El plan por pasos está en [PLAN.md](PLAN.md).
