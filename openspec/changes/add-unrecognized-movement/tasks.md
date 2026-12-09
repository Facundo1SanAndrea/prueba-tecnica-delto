# Tasks

## 1. Identificador del movimiento y soporte en los tickets

- [x] 1.1 En `src/nimbo/clients.py`: `movement_id(client_id, position)` con `hashlib.sha256` (decisión 1), campo `id` de `Movement` calculado en `_parse_client` y `find_movement(client, movement_id)` que busca solo en `client.movements` (decisión 2). Ajustar los `Movement(...)` de `tests/test_clients.py`. Verificar con `uv run ruff check .`
- [x] 1.2 En `src/nimbo/tickets.py`: `CATEGORY_UNRECOGNIZED_MOVEMENT` fuera de `ESCALATION_CATEGORIES`, `details` opcional en `create_ticket` y `find_ticket(connection, *, client_id, category, movement_id)` con `json_extract` (decisiones 4 y 5)
- [x] 1.3 Tests: en `tests/test_clients.py`, el primer movimiento de Lucía tiene el identificador fijado (`mov-c61357`), ningún identificador se repite en `clientes.json`, el formato es `mov-` y 6 hexadecimales, `find_movement` encuentra el propio y devuelve `None` para uno de otro cliente o inventado; en `tests/test_tickets.py`, `details` se guarda tal cual, `find_ticket` encuentra por cliente, categoría e identificador y no confunde otro cliente, otra categoría u otro identificador. Verificar con `uv run pytest` y comprobación por mutación (`hash()` en vez de `hashlib`; búsqueda sobre todos los clientes), borrando `__pycache__` antes de cada corrida
- [ ] 1.4 Revisión del usuario y commit

## 2. Tool e identificador en `get_movements`

- [x] 2.1 En `src/nimbo/tools.py`: `get_movements` devuelve `id` en cada movimiento; `REPORT_UNRECOGNIZED_MOVEMENT_TOOL` (solo con cliente) y `_report_unrecognized_movement`, con `MOVEMENT_ERROR`, el motivo fijo, `details` desde el `Movement`, deduplicación con `find_ticket` sin llamar a `open_ticket`, y `open_ticket` con `details` (decisiones 3 a 5). Verificar con `uv run ruff check .`
- [x] 2.2 Tests en `tests/test_tools.py`: definiciones con y sin cliente (cinco y dos tools), esquema solo con `movement_id` y `reason`, el identificador igual con y sin filtro de moneda, ticket con cliente, categoría, prioridad y `details` del código aunque el input traiga otros, motivo fijo sin `reason`, identificador de otro cliente o inventado da error sin ticket, mismo movimiento devuelve el mismo número sin otra fila (también con otra conexión a la misma base, como después de un reinicio), dos movimientos dan dos tickets, un ticket previo de `escalate_to_human` no impide el reporte, `escalate_to_human` rechaza la categoría nueva, sin cliente la tool no se ofrece y llamarla da error sin ticket; en `tests/test_handle_message.py` con el `FakeLLM`: `get_movements` y después el reporte traen la confirmación fija, y un segundo reporte del mismo movimiento no trae otra. Verificar con `uv run pytest` y comprobación por mutación (cliente tomado del input, `details` tomados del input, prioridad tomada del input, sin deduplicar, categoría nueva aceptada por `escalate_to_human`)
- [ ] 2.3 Revisión del usuario y commit

## 3. Prompt, pruebas manuales y cierre

- [ ] 3.1 `prompt.py` con los borradores de la decisión 6. **El usuario revisa el texto antes de seguir.** Tests de dato fijo en `tests/test_prompt.py`. Verificar con `uv run pytest`
- [ ] 3.2 Pruebas manuales con `uv run nimbo` y la API real: Lucía ve sus movimientos en un turno y en el siguiente no reconoce la "Compra en el exterior" (reporta sin pedir datos, consejo de la tarjeta sin decir que la bloqueó, confirmación con el número, no muestra el identificador); el mismo movimiento otra vez (mismo número, sin confirmación nueva); un movimiento que no existe (no hay ticket de prioridad alta, ofrece derivar como reclamo); Martín no reconoce el "Sueldo"; revisar `details` en `nimbo.db`. Anotar los resultados en esta tarea
- [ ] 3.3 Cierre: `uv run ruff format --check .`, `uv run ruff check .`, `uv run pytest` sin credenciales y `openspec validate add-unrecognized-movement --strict` en verde; `DECISIONES.md` (solo agregando: decisiones del explore, el supuesto del consejo de la tarjeta para el README y los límites, incluido el del identificador que depende de la posición en `clientes.json`: si el archivo cambia de orden o se inserta un movimiento en el medio, los ids se corren y un ticket viejo podría apuntar a otro movimiento; un banco real tendría un id de origen, la opción D descartada); `PLAN.md` (feature 2 del cambio de alcance); `CLAUDE.md` (tabla de changes y estado actual)
- [ ] 3.4 Revisión del usuario y commit

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
