# Tasks

## 1. Tickets y base de datos

- [x] 1.1 En `src/nimbo/config.py`, `db_path()` (decisión 8) con su test en `tests/test_config.py` (por defecto `nimbo.db` en la raíz, relativa resuelta contra la raíz, absoluta tal cual); `NIMBO_DB_PATH` documentada en `.env.example`. Verificar con `uv run pytest`
- [x] 1.2 En `src/nimbo/tickets.py`: constantes de categorías y prioridades, `connect(path)` con el esquema de la decisión 2, `new_ticket_number(choice)` y `create_ticket(...)` con `mask_sensitive` sobre `reason`, `UNIQUE` y hasta 5 intentos ante colisión (decisiones 1 a 3). Verificar con `uv run ruff check .`
- [x] 1.3 Tests en `tests/test_tickets.py` con base en `tmp_path`: la base nueva se crea con la tabla vacía; forma del número sobre muchos generados (patrón alternado, sin 0, 1, I, L, O, nunca dos dígitos seguidos); `mask_sensitive("mi código de gestión es NIM-K7Q4M2")` no cambia el texto ni encuentra nada; colisión con un generador inyectado (se guarda el segundo número) y error después de 5 colisiones; `client_id` NULL; `reason` con "mi clave es Nimbo2024" guarda la máscara y nunca "Nimbo2024"; `details` y `conversation` NULL. Verificar con `uv run pytest` y comprobación por mutación (patrón del número con dos dígitos seguidos, letras confusas permitidas, `reason` guardado sin enmascarar), borrando `__pycache__` antes de cada corrida
- [ ] 1.4 Revisión del usuario y commit

## 2. Tool, sesión y confirmación

- [ ] 2.1 En `src/nimbo/tools.py`: `ESCALATE_TO_HUMAN_TOOL` (decisión 4), ofrecida siempre; `run_tool` recibe `db`; `open_ticket(session, db, ...)` (cliente de la sesión, anota en `session.new_tickets`) y `_escalate`, que valida, usa `open_ticket` con prioridad `normal` fija y respeta un ticket por conversación (decisiones 5 y 6). En `session.py`, `Session.ticket_number` (que `/login` y `/logout` vuelven a `None`) y `Session.new_tickets`. En `agent.py`, `Assistant.db` y su paso a `run_tool`. Verificar con `uv run ruff check .`
- [ ] 2.2 En `agent.py`, `Reply.ticket_notices` y `TICKET_NOTICE`: `handle_message` vacía `session.new_tickets` al empezar y arma una confirmación por cada ticket nuevo, en orden, también cuando el turno falla (decisión 6). En `channels/terminal.py`, las confirmaciones después del texto y `build_assistant()` que abre la base con `db_path()`. Verificar con `uv run ruff check .`
- [ ] 2.3 Tests: en `tests/test_tools.py`, definiciones con y sin sesión (cuatro tools con cliente, dos sin), esquema de `escalate_to_human` solo con `reason` y `category`, ticket con el cliente de la sesión aunque el input traiga otro `client_id`, sin sesión NULL, `priority` del input ignorada, categoría inválida y motivo vacío dan error sin ticket, segundo llamado devuelve el mismo número sin otra fila, después de `/login` o `/logout` se crea otro; en `tests/test_handle_message.py` con el `FakeLLM`: el turno que crea el ticket trae la confirmación fija y el historial no la tiene, un segundo llamado no trae confirmación nueva, ticket y después error de la API traen `ERROR_MESSAGE` y la confirmación, dos tickets distintos en el mismo turno (con una tool de prueba que llama dos veces a `open_ticket`) traen dos confirmaciones en orden, y un turno sin tickets no arrastra confirmaciones del turno anterior; en `tests/test_terminal.py`, las confirmaciones se imprimen después del texto y el test del cliente real usa `NIMBO_DB_PATH` en `tmp_path` (ningún test crea `nimbo.db`). Verificar con `uv run pytest` y comprobación por mutación (cliente tomado del input en vez de la sesión, prioridad tomada del input, sin el chequeo de un ticket por conversación, solo la primera confirmación del turno, `new_tickets` sin vaciar al empezar el turno)
- [ ] 2.4 Revisión del usuario y commit

## 3. Prompt, pruebas manuales y cierre

- [ ] 3.1 `NO_FAQ_RESULTS` y el prompt con los borradores de la decisión 7. **El usuario revisa el texto antes de seguir.** Tests de dato fijo en `tests/test_prompt.py` y `tests/test_tools.py` (derivación con consentimiento, sin derivar por pérdida o robo, sin inventar números, el 0800 como alternativa). Verificar con `uv run pytest`
- [ ] 3.2 Pruebas manuales con `uv run nimbo` y la API real: reclamo identificado (pide consentimiento, crea el ticket, confirmación con el número); "quiero hablar con una persona" sin `/login` (ticket sin cliente); "¿cómo pido un préstamo?" (ofrece derivar y el 0800, crea el ticket solo si se acepta); "me robaron la tarjeta" (no deriva); segundo pedido en la misma conversación (mismo número); revisar los tickets en `nimbo.db`. Anotar los resultados en esta tarea; un ajuste del prompt vuelve a correr `uv run pytest`
- [ ] 3.3 Cierre: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` sin credenciales y `openspec validate add-human-escalation --strict` en verde; `DECISIONES.md` (solo agregando: decisiones del explore, límites del cliente no identificado y del DNI en el motivo, pendiente (g) resuelto); `PLAN.md` (feature 1 del cambio de alcance y Paso 7); `CLAUDE.md` (tabla de changes y estado actual)
- [ ] 3.4 Revisión del usuario y commit

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
