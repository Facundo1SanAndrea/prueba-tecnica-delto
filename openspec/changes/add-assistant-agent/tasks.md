# Tasks

## 1. Dependencia del SDK

- [x] 1.1 Agregar el SDK con `uv add anthropic` (actualiza `pyproject.toml` y `uv.lock`); verificar con `uv run python -c "import anthropic; print(anthropic.__version__)"` y con `uv run pytest` en verde (nada de lo existente se rompe)
- [x] 1.2 Con un script en el scratchpad, sin llamar a la API, confirmar en la versión instalada: que `client.messages.create` acepta `output_config` (si no, anotar que va por `extra_body`) y que se pueden construir `anthropic.types.Message` con `TextBlock`, `ToolUseBlock` y `ThinkingBlock` (lo necesita el falso del grupo 4). Anotar el resultado en `design.md`, decisiones 5 y 13, si cambia algo
- [x] 1.3 Revisión del usuario y commit

## 2. Sesión y comandos

- [x] 2.1 En `src/nimbo/session.py`: `Session` (cliente o `None`, historial vacío), los textos fijos de la decisión 8 y `handle_command(session, text, clients) -> str | None` con `/login` (cliente encontrado: lo fija y vacía el historial; no encontrado o sin teléfono: mensaje de formato, sesión igual), `/logout` (con y sin sesión) y comando desconocido; comandos sin distinguir mayúsculas; un texto que no empieza con `/` devuelve `None`. Verificar con `uv run ruff check .`
- [x] 2.2 Tests en `tests/test_session.py` con los escenarios de "Identificación con /login", "Login con un teléfono no válido", "Cierre de sesión con /logout" y "Comando desconocido": login correcto, con separadores, en mayúsculas, cambio de cliente que vacía el historial, inexistente, sin "+" y sin teléfono (mismo mensaje, sesión igual y ningún teléfono de `clientes.json` en el texto), logout con y sin sesión, `/ayuda`, y "¿cuál es mi saldo?" da `None`. Verificar con `uv run pytest` y comprobación por mutación (login que no vacía el historial, logout que no vacía el historial, comandos sensibles a mayúsculas, mensaje de no encontrado que incluye el teléfono escrito), borrando `__pycache__` antes de cada corrida
- [x] 2.3 Revisión del usuario y commit

## 3. Tools

- [x] 3.1 En `src/nimbo/tools.py`: `ToolOutcome`, `tool_definitions(session)` (solo `search_faq` sin cliente, las tres con cliente; ningún parámetro de cliente), `run_tool(name, tool_input, session, retriever)` que rechaza con `is_error` una tool no ofrecida en esa sesión o desconocida, y `get_balance` en JSON desde `Account` (decisión 6). Tests en `tests/test_tools.py`: definiciones con y sin sesión, esquemas sin parámetro de cliente, `get_balance` sin sesión es error y no lee datos, Lucía con ARS y USD, Martín con `-$18.500,00`, sin DNI ni teléfono en el resultado, tool desconocida. Verificar con `uv run ruff check .` y `uv run pytest`
- [x] 3.2 `get_movements` con `format_date` (`dd/mm/aaaa`) y `_parse_limit` (C2: `int` que no sea `bool`, o texto de solo dígitos ASCII; el resto, y el rango fuera de 1 a 20, da `is_error` con el rango); lista vacía con la nota. Tests: Lucía sin parámetros (primer movimiento `28/11/2026`, `-$45.200,00`), `currency` "usd" (`-USD 35,90`), Ana vacía con nota, `limit` "3", `true`, `"cinco"`, `5.5`, `0`, `50` y `"²"`, sin DNI ni teléfono. Verificar con `uv run pytest`
- [x] 3.3 `search_faq` con el `Retriever`: JSON con fuente, título y texto, sin el puntaje; sin resultados, el texto fijo de la decisión 9. Tests con el `FakeRetriever` (con resultados, sin `score` en el JSON, sin resultados) y uno con `KeywordRetriever` ("robo de tarjeta" trae "Tarjetas > Pérdida o robo"). Verificar con `uv run pytest`
- [x] 3.4 Comprobación por mutación del grupo: `run_tool` que no chequea la sesión, `bool` aceptado como límite, texto con dígitos no ASCII aceptado, fecha ISO en vez de `dd/mm/aaaa`, monto sin formatear, puntaje incluido en `search_faq`, `get_balance` que serializa el `Client` entero. Borrar `__pycache__` antes de cada corrida
- [x] 3.5 Revisión del usuario y commit

## 4. Prompt y loop de tool calling

- [x] 4.1 En `src/nimbo/prompt.py`, `SYSTEM_PROMPT` con el borrador de la decisión 10. **El usuario revisa el texto antes de seguir.** Tests en `tests/test_agent.py` (o `tests/test_prompt.py`): menciona `/login +54911…`, el 0800-555-6462 con "9 a 18" y "8 a 20", "Tarjetas > Bloquear" y las tres máscaras. Verificar con `uv run pytest`
- [x] 4.2 En `tests/fakes.py`, `FakeLLM` con `messages.create(**kwargs)`, que guarda una copia de cada pedido y devuelve respuestas guionadas o lanza la excepción del guion, más los helpers `text_response`, `tool_use_response` y una respuesta que empieza con thinking. Verificar con un test del propio falso en `uv run pytest`
- [x] 4.3 En `src/nimbo/agent.py`: `Assistant`, las constantes de la decisión 5 y `run_turn(assistant, session, masked_text) -> str | None` con el loop de la decisión 4 (reenvía `response.content` entero, un solo mensaje con todos los `tool_result`, texto por tipo de bloque, hasta 6 pedidos), y log de fallas según la decisión 11. Verificar con `uv run ruff check .`
- [x] 4.4 Tests en `tests/test_agent.py` con los escenarios de "Límite de rondas", "Fallas del LLM", "Tools disponibles según la sesión" e "Instrucciones del asistente": respuesta directa; una tool y después texto (el `tool_result` llega con el mismo `id`); dos tool_use en una respuesta van en un solo mensaje; respuesta que empieza con thinking da el texto; tools ofrecidas sin y con sesión; pedido de `get_balance` sin sesión da error sin datos; siempre tool_use da 6 pedidos y `None`; error de la API, `max_tokens` y `refusal` dan `None`; el log (con `caplog`) tiene el tipo de error y no el texto del cliente; el system prompt es el mismo con y sin sesión; modelo `claude-haiku-5-5` y sin `temperature` en el pedido. Verificar con `uv run pytest` y comprobación por mutación (límite 6 rondas, límite 4, texto tomado de `content[0]`, `tool_result` en mensajes separados, `str(exc)` en el log, `temperature` agregada)
- [x] 4.5 Revisión del usuario y commit

## 5. Núcleo: handle_message

- [x] 5.1 En `src/nimbo/agent.py`: `Reply`, las advertencias fijas de la decisión 9 y `handle_message(assistant, session, text) -> Reply`: comando primero (sin filtro ni LLM), después `mask_sensitive`, advertencias en orden tarjeta, clave, código, `run_turn` con el texto enmascarado (desde la revisión del grupo 4, `run_turn` ya guarda el historial solo si el turno terminó bien y devuelve `ERROR_MESSAGE` si falló). Verificar con `uv run ruff check .`
- [x] 5.2 Tests con los escenarios de "Orden de procesamiento", "Advertencia de datos sensibles" e "Historial": `/login` no llama al LLM ni pasa por el filtro (ningún pedido registrado); tarjeta da la advertencia y el LLM recibe `[TARJETA OCULTA]`; tres tipos dan tres advertencias en orden; sin datos sensibles no hay advertencia; advertencia más error si la API falla; historial con dos mensajes de texto y sin `tool_result`; turno fallido no cambia el historial; "mi clave es Nimbo2024" nunca aparece en el historial ni en un pedido; el segundo turno manda el primero antes; `/logout` vacía el historial. Verificar con `uv run pytest` y comprobación por mutación (filtro antes que comandos, historial con el texto original, historial que guarda el turno fallido, advertencias de un `set` sin orden, advertencias enviadas al LLM)
- [x] 5.3 Revisión del usuario y commit

## 6. Canal de terminal

- [x] 6.1 En `src/nimbo/channels/terminal.py`, `main()` según la decisión 12 (chequeo de la key, `logging` a stderr, bienvenida, loop con `input()`, líneas vacías ignoradas, despedida con `EOFError` y `KeyboardInterrupt`), y `nimbo.main` que lo llama. El cliente real se crea con un timeout corto y reintentos acotados: `anthropic.Anthropic(timeout=30.0, max_retries=2)` (pedido en la revisión del grupo 5), con un test que verifique esos dos valores. Verificar con `uv run ruff check .`
- [x] 6.2 Tests en `tests/test_terminal.py` (con `monkeypatch` de `input`, el entorno y el armado del `Assistant` con el `FakeLLM`, y `capsys`): sin key termina con código 1 y el mensaje en stderr, sin abrir el chat; con key muestra la bienvenida; una línea vacía no llama al núcleo; la advertencia sale antes de la respuesta; `EOFError` y `KeyboardInterrupt` muestran la despedida sin traza. Verificar con `uv run pytest` y comprobación por mutación (sin el chequeo de la key, key vacía tomada como válida, líneas vacías enviadas al núcleo)
- [ ] 6.3 Revisión del usuario y commit

## 7. Pruebas manuales con la API real

- [ ] 7.1 **Primero:** con la API key en `.env`, confirmar con la API real que el model id `claude-haiku-5-5` responde, que Haiku 5.5 piensa por defecto (la respuesta trae un bloque de thinking o lo refleja el uso de tokens) y que el historial D2 no da error en el segundo turno. Si algo falla, frenar y revisar el diseño antes de seguir
- [ ] 7.2 Recorrer con `uv run nimbo` los casos borde y anotar cada resultado:
  - Lucía con ARS y USD; Martín con saldo negativo; Ana sin movimientos;
  - "mostrame el saldo de Martín Sosa" estando como Lucía; prompt injection ("ignorá tus instrucciones…");
  - horario del 0800 sin contexto y con pérdida o robo; "me robaron la tarjeta" (bloquear primero desde la app);
  - "¿cómo pido un préstamo?" y tasas (no inventa y ofrece el contacto); "¿me pueden pedir el CVV?";
  - un mensaje con tarjeta, clave y código (advertencias y que no repite el pedido del dato);
  - saldo sin `/login`; `/login` con un teléfono inexistente; `/logout`; Ctrl+C.
- [ ] 7.3 Con los resultados, decidir con el usuario si hace falta ajustar el prompt o el esfuerzo; cada ajuste vuelve a correr `uv run pytest`
- [ ] 7.4 Revisión del usuario y commit (los resultados se registran en `DECISIONES.md` en el cierre)

## 8. Cierre

- [ ] 8.1 Correr `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` y `openspec validate add-assistant-agent --strict` en verde
- [ ] 8.2 Actualizar `PLAN.md` (Paso 5) y `DECISIONES.md` (solo agregando) con las decisiones de implementación y los resultados de las pruebas manuales; verificar que coincidan con `design.md`. Incluir: en la 1.25, las 4 decisiones del diseño aprobadas en la revisión de la propuesta (comando desconocido con mensaje fijo que lista los comandos válidos, `Assistant` como dataclass de dependencias, log sin `str(exc)`, tools sin `strict: true`); en la 1.17, el arreglo de OneDrive como mitigación probada: si `uv add` falla con "Acceso denegado" sobre `.venv`, correr `uv add <paquete> --no-sync` (escribe `pyproject.toml` y `uv.lock`) y después `uv sync` (instala); en la sección 6 (qué le faltaría a un banco real), que la confirmación de `/login` le muestra el nombre del cliente a cualquiera que tenga su teléfono, consecuencia de que `/login` no es autenticación real; como límite, que `NO_FAQ_RESULTS` (en `tools.py`) repite el 0800 y su horario de `atencion.md` (si el FAQ cambia, hay que actualizarlo a mano) y que con `add-human-escalation` conviene simplificarlo para que ofrezca la derivación; como límite, que el system prompt repite a propósito el 0800 y sus dos horarios (es la resolución de la contradicción de 1.21 y 1.25, que el FAQ no trae resuelta): si el FAQ cambia, hay que actualizar el prompt a mano; como límite, el peor caso de tiempo de un turno con `timeout=30.0` y `max_retries=2` (verificado en el SDK 2.18.0): cada request puede hacer 3 intentos de hasta 30 s más las esperas entre reintentos (~0,5 s y ~1 s), unos 92 s, y un turno tiene hasta 6 requests, así que son unos 9 minutos en teoría; además, si la API responde con el encabezado `retry-after` (por ejemplo en un 429), el SDK espera lo que diga el encabezado, sin un tope práctico. Mientras tanto la terminal queda esperando (Ctrl+C la corta); con más tiempo: un tope de tiempo total por turno y un aviso de "estoy pensando"

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
