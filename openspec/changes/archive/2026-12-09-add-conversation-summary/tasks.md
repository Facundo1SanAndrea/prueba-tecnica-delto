# Tasks

## 1. Transcripción, sesión y tickets

- [x] 1.1 En `src/nimbo/session.py`: `Session.current_message` y `conversation_text(history, current_message)` con el formato, el tope de 10 turnos y la marca (decisiones 2 a 4). En `src/nimbo/tickets.py`: `conversation` en `create_ticket` y en `add_reason` (que la reemplaza), pasada por `mask_sensitive` (decisiones 5 y 6). En `src/nimbo/agent.py`: `handle_message` vacía `current_message` al empezar el turno y lo asigna con el texto enmascarado antes de `run_turn`. En `src/nimbo/tools.py`: `open_ticket` y `_escalate` pasan la transcripción; el reporte repetido no la toca. Verificar con `uv run ruff check .`
- [x] 1.2 Tests: `conversation_text` (formato exacto con "Cliente:" y "Asistente:" y línea en blanco, mensaje actual al final, solo el actual, `None` sin nada, 12 turnos dan la marca "[se omitieron 4 mensajes anteriores]" y los últimos 20 mensajes, 10 turnos exactos sin marca, mensaje de varias líneas entero); `create_ticket` y `add_reason` guardan la conversación enmascarada (historial con "mi clave es Nimbo2024" crudo guarda la máscara); con el `FakeLLM`: derivación en el tercer turno con los dos anteriores y el actual, mensaje con tarjeta guarda la máscara, turno que falla después del ticket guarda la conversación, un comando vacía `current_message`, segunda derivación reemplaza la conversación, reporte repetido no la toca, Lucía escribe, `/login` como Martín y deriva sin que aparezca lo de Lucía. Verificar con `uv run pytest` y comprobación por mutación (`current_message` con el texto crudo, sin `mask_sensitive` al guardar, la transcripción lee un registro que `/login` no vacía, `current_message` sin vaciar al empezar el turno), borrando `__pycache__` antes de cada corrida
- [x] 1.3 Revisión del usuario y commit (`e64e3ce`)

## 2. Pruebas manuales y cierre

- [x] 2.1 Pruebas manuales con `uv run nimbo` y la API real: varios turnos y después una derivación (la conversación del ticket con los turnos y el mensaje actual); un mensaje con una tarjeta antes de reportar un movimiento (la máscara en la conversación); `/login` con otro cliente y una derivación (sin lo anterior); una segunda derivación (la conversación reemplazada); revisar `conversation` en `nimbo.db`. Anotar los resultados en esta tarea
  - Recorrido (9/12): Lucía comparte una tarjeta, reporta un movimiento, reclama un cobro de Netflix y vuelve a pedir una persona; `/logout`; consulta de un préstamo sin login; `/login` como Martín y su reclamo.
  - Enmascarado: ninguna conversación de la base tiene `4111`; todas muestran `[TARJETA OCULTA]`.
  - Reporte `NIM-W7U5P4`: la conversación termina con el mensaje del turno que lo creó (el `current_message`).
  - Reclamo `NIM-K9R4C4`: la conversación llega hasta "otra cosa", el segundo pedido de persona; `add_reason` la reemplazó.
  - Ticket de Martín `NIM-D7M7B3`: solo su mensaje, nada de Lucía ni de la consulta del préstamo (corte del `/login` y `/logout`).
  - Observación: en el reporte el modelo dijo "como es un gasto hecho con tu tarjeta", afirmando el medio de pago en vez del condicional de la regla del prompt. El consejo es seguro (bloquear y llamar al 0800), así que no se corrige: se documenta como límite del prompt en `DECISIONES.md` 1.28.
- [x] 2.2 Cierre: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` sin credenciales y `openspec validate add-conversation-summary --strict` en verde; `DECISIONES.md` (solo agregando: decisiones del explore, límites del corte del `/login`, sin tope por mensaje y el reemplazo con `add_reason`, el resumen por LLM para "con más tiempo"); `PLAN.md` (feature 3 del cambio de alcance); `CLAUDE.md` (estado actual)
- [x] 2.3 Revisión del usuario y commit

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
