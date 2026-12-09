# Design

## Context

- Ver `proposal.md`. Las decisiones del explore las tomó el usuario el 9/12 (se registran en `DECISIONES.md` en el cierre).
- Todo turno pasa por `handle_message`: un comando se responde en `handle_command`; lo demás pasa por `mask_sensitive` (que devuelve los tipos encontrados) y por `run_turn`, único lugar donde se ejecutan las tools (`run_tool` devuelve un `ToolOutcome`).
- `Session` ya guarda datos del turno que se vacían al empezar (`new_tickets`, `current_message`). `Assistant.db` es la conexión a `nimbo.db`, que hoy crea `tickets.connect`.
- El `call.name` de una tool lo escribe el modelo: puede ser un nombre inventado.

## Goals / Non-Goals

**Goals:**
- Medir por turno con valores cerrados, sin texto, con filas exactas testeables sin la API.
- Que la medición nunca cambie lo que recibe el cliente.

**Non-Goals:**
- Pregunta de satisfacción, filtros por fecha, métricas por cliente.

## Decisions

### 1. Cómo llega el dato de la tool (decisión del usuario: etiqueta fija en `ToolOutcome`)
- `ToolOutcome` suma `label` (`ok`, `sin_resultados`, `error`, `ticket_nuevo`, `ticket_existente`) y `topic` (el título de la primera sección del FAQ, como `tarjetas.md > Pérdida o robo`, o la categoría del ticket). Cada tool los fija junto a la lógica que los produce. `run_turn` anota `(tool, label, topic)` en `session.turn_tools`, que `handle_message` vacía al empezar el turno.
- **Elegida.** Pros: la etiqueta vive junto a la lógica que la produce y es testeable con valores exactos; mismo patrón que `new_tickets`; un turno que falla en la tercera ronda conserva lo de las dos primeras. Contras: tocar cada tool.
- Alternativas: que `run_turn` devuelva respuesta y eventos (cambia la firma y los `return ERROR_MESSAGE` tempranos pierden lo hecho); anotar solo el nombre y `is_error` (se pierden la sección, la categoría y "sin resultados").

### 2. Tablas (decisión del usuario: dos tablas)
- `turns(id, day, conversation_id, identified, kind, outcome)`: `kind` es `mensaje` o `comando`; `outcome` es el resultado del turno o el valor del comando.
- `turn_events(id, turn_id, kind, value, label)`: `kind` entre `tool` (`value` el nombre, `label` la etiqueta), `faq_section`, `ticket_category` y `sensitive` (`tarjeta`, `clave`, `codigo`).
- **Elegida.** Pros: se cuenta con un `GROUP BY`; es fácil testear que cada valor sale de un conjunto cerrado. Contras: dos tablas.
- Alternativas: columnas JSON (hace falta `json_each` y el JSON es un lugar cómodo para que se cuele texto); una columna por tool (cada tool nueva cambia el esquema y no entran el título ni la categoría).

### 3. Sección del FAQ (decisión del usuario: la primera devuelta)
- Solo la de mayor puntaje. Alternativa: las tres (infla los conteos con secciones que el modelo descartó). Límite: no se sabe si el modelo la usó, y una repregunta respondida desde el historial (D2) no registra ninguna.

### 4. Solo el día, inyectable (decisión del usuario)
- `Assistant` suma `today: Callable[[], datetime.date]`, con `datetime.date.today` por defecto; no hay `date.today()` suelto. Los tests pasan un día fijo y comparan filas exactas.
- Por qué el día y no la hora: con la hora exacta, un turno se cruza con un ticket (que tiene `client_id` y la hora) y se sabe de quién era la conversación. Alternativa: la hora (más análisis, permite el cruce).

### 5. Resultado del turno (decisión del usuario)
- `classify_turn(failed, tools)`, función pura, con el primero que aplique: `error` (la respuesta fue `ERROR_MESSAGE`), `derivado` (alguna etiqueta `ticket_nuevo` o `ticket_existente`), `con_datos` (`get_balance` o `get_movements` con `ok`, o `search_faq` con `ok`), `sin_informacion` (`search_faq` con `sin_resultados`), `error` (hubo tools y todas terminaron con `error`), `sin_tools` (no hubo tools).
- Regla agregada en la revisión de los artefactos (decisión del usuario): un turno que usó tools y todas fallaron no es `sin_tools`, que diría que respondió sin consultar. Si hubo un error y después una tool con otra etiqueta (el modelo corrigió el input), gana esa: el orden ya lo resuelve, porque `con_datos`, `derivado` y `sin_informacion` van antes.
- `derivado` se muestra aparte del éxito; `sin_tools` se muestra como "respuesta sin consulta".
- Límite: el modelo puede decir "no tengo esa información" después de que el FAQ devolvió secciones; el turno cuenta como `con_datos`.

### 6. Id de conversación (decisión del usuario)
- `Session.conversation_id`, con `secrets.token_hex(8)` al crear la sesión y de nuevo en cada `/login` exitoso y cada `/logout`. Nunca un hash del cliente (sería un seudónimo reidentificable). Coincide con el corte del historial del `/login` (1.28).

### 7. Comandos (decisión del usuario: fila con valor cerrado, fuera de los porcentajes)
- `handle_command` devuelve el texto y qué pasó (`login_ok`, `login_fallido`, `logout`, `desconocido`); nunca el argumento.
- La fila va a la conversación en la que se escribió el comando (el id del principio del turno). Por qué: es una regla simple y el `/logout` queda en la conversación que cierra. Alternativa: el `/login` en la conversación nueva (regla distinta por comando).
- Alternativa al valor de retorno: deducir qué pasó comparando el texto de la respuesta con las constantes (frágil: `LOGIN_OK` lleva el nombre).

### 8. Dónde se crean las tablas
- **Elegida: `tickets.connect` crea también las tablas de métricas** (el esquema vive en `metrics.py`). Por qué: toda conexión, también la `:memory:` de los tests, tiene las tablas.
- Alternativa: que la terminal las cree aparte. Contra: un test que arma su `Assistant` con `connect(":memory:")` no tendría las tablas, y el `except sqlite3.Error` de la decisión 9 escondería que no se mide nada.

### 9. Si falla la escritura (decisión del usuario)
- `handle_message` escribe el registro al final, con `try/except sqlite3.Error`, y loguea solo el tipo del error; la respuesta sale igual. Otro tipo de excepción (un bug) no se atrapa, para que los tests lo vean.

### 10. Nombre de tool desconocido
- `run_turn` guarda el nombre solo si está en la lista de tools conocidas; si no, `desconocida`. Por qué: `call.name` lo escribe el modelo y es texto libre.

### 11. `nimbo-stats` (decisión del usuario: solo totales, solo lectura)
- `stats.py`: `collect(connection) -> Stats` (las consultas) y `format_stats(stats) -> str` (el texto), puras; `main()` abre `file:<ruta>?mode=ro` con `uri=True`. Si el archivo no existe o no tiene las tablas: "Todavía no hay datos." sin crearlo. Porcentajes al estilo argentino (`53,4 %`).
- Una línea con las conversaciones que tuvieron al menos una derivación, sobre el total de conversaciones (solo las que tuvieron turnos de mensaje).

## Risks / Trade-offs

- ["Pudo ayudar" se aproxima con señales del código] → Documentado; la pregunta de satisfacción queda para "con más tiempo".
- [Un bug en el registro que no sea `sqlite3.Error` rompe el turno] → Elegido a propósito por el usuario; tests de punta a punta con `FakeLLM`.
- [El título de una sección del FAQ es texto] → Es texto del banco, no del cliente; viene del retriever, no del modelo.
- [Una persona que se identifica a mitad cuenta como dos conversaciones] → Consecuencia del id nuevo en `/login`; se acepta por privacidad.
