# Tasks

## 1. Tablas, etiquetas y clasificación

- [x] 1.1 `src/nimbo/metrics.py` nuevo: esquema de `turns` y `turn_events` (decisión 2), constantes de los conjuntos cerrados, `classify_turn(failed, tools)` (decisión 5) y `record_turn(connection, ...)`. `tickets.connect` crea también estas tablas (decisión 8). En `src/nimbo/tools.py`: `ToolOutcome` con `label` y `topic`, fijados en cada tool (decisiones 1 y 3). Verificar con `uv run ruff check .`
- [x] 1.2 Tests: `classify_turn` (cada resultado y la prioridad: turno fallido más derivación da `error`, FAQ sin resultados más saldo da `con_datos`; tools solo con `error` dan `error` y nunca `sin_tools`; `error` y después `ok` da `con_datos`; `error` más derivación da `derivado`); `label` y `topic` de cada tool (saldo, movimientos, FAQ con y sin resultados, error de input, derivación nueva y repetida, reporte nuevo y repetido, tool no ofrecida); `record_turn` escribe las filas exactas; `connect(":memory:")` tiene las tablas. Verificar con `uv run pytest`
- [x] 1.3 Revisión del usuario y commit (`d98fe42`)

## 2. Registro en cada turno

- [x] 2.1 `src/nimbo/session.py`: `conversation_id` al azar, nuevo en `/login` exitoso y `/logout` (decisión 6); `turn_tools`; `handle_command` devuelve también qué pasó (decisión 7). `src/nimbo/agent.py`: `Assistant.today` (decisión 4); `run_turn` anota `(tool, label, topic)` con el nombre normalizado (decisión 10); `handle_message` vacía `turn_tools` al empezar y escribe el registro al final, también en un comando o un turno que falla, atrapando solo `sqlite3.Error` (decisión 9). Verificar con `uv run ruff check .`
- [x] 2.2 Tests con el `FakeLLM` y un día fijo: filas exactas para saludo, saldo, FAQ sin resultados, derivación, turno que falla después de un ticket y mensaje con tarjeta; comandos (`login_ok`, `login_fallido`, `logout`, `desconocido`) en la conversación donde se escribieron; id distinto después de `/login` y `/logout`, igual después de un `/login` fallido; falla de la base (respuesta igual, log sin texto); test del canario (marca en mensaje, `query`, `reason`, tool inventada y teléfono de un `/login` fallido; ninguna columna la contiene). Verificar con `uv run pytest` y comprobación por mutación de "nunca se guarda texto" (nombre de tool sin normalizar, `query` como etiqueta, `reason` como etiqueta, argumento del `/login`, texto del mensaje o la respuesta), borrando `__pycache__` antes de cada corrida
- [x] 2.3 Revisión del usuario y commit (`c800217`; la 3.1 en `46ad8c0`)

## 3. Reporte, pruebas manuales y cierre

- [x] 3.1 `src/nimbo/stats.py` nuevo: `collect`, `format_stats` y `main` (decisión 11); script `nimbo-stats` en `pyproject.toml`. Tests: salida exacta con datos fijos (porcentajes con coma, comandos fuera de los porcentajes, línea de conversaciones con derivación), base sin tablas y base inexistente que no se crea. Verificar con `uv run pytest` y `uv run nimbo-stats`
- [x] 3.2 Pruebas manuales con `uv run nimbo` y la API real: varias conversaciones (saldo, FAQ, consulta sin información, derivación, reporte, tarjeta compartida, `/login` fallido) y después `uv run nimbo-stats`; revisar en `nimbo.db` que no hay texto. Anotar los resultados en esta tarea
  - Hechas por el autor (9/12) con la API real, contra una base descartable en `%TEMP%` (no `nimbo.db`).
  - `nimbo-stats`: 4 conversaciones y 10 turnos de mensaje; 50,0 % con cliente identificado; 2 de 4 conversaciones con derivación; tickets `reclamo` 1 y `movimiento_no_reconocido` 1; datos sensibles tarjeta 1 y clave 1; comandos `login_ok` 2, `login_fallido` 1, `logout` 4.
  - Los acentos se ven bien en la consola del autor: no hace falta `reconfigure` (solo se rompen al pasar la salida por Git Bash).
  - Volcado de `turns` y `turn_events`: no aparecen `4111`, `4321`, el teléfono del `/login` fallido ni ninguna frase del autor.
  - Límite (a): "¿cómo pido un préstamo?" devolvió una sección que no trata el tema (`atencion.md > Atención al cliente`); el modelo respondió "no encuentro información" y el turno quedó `con_datos`.
  - Límite (b): los movimientos de Ana, que no tiene ninguno, cuentan como `con_datos`: `get_movements` devuelve `ok` con la lista vacía.
  - Los dos límites van a `DECISIONES.md` 1.29 y al README; no se corrigen.
- [x] 3.3 Cierre: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` sin credenciales y `openspec validate add-conversation-metrics --strict` en verde; `DECISIONES.md` (solo agregando: decisiones del explore, límites de "pudo ayudar" y de la sección del FAQ); `PLAN.md` (feature 4); `CLAUDE.md` (estado actual)
- [x] 3.4 Revisión del usuario y commit (`84bf9b3`)

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
