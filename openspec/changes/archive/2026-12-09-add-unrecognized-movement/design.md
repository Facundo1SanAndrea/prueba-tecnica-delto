# Design

## Context

- Ver `proposal.md`. Las decisiones del explore las tomó el usuario el 9/12 (se registran en `DECISIONES.md` en el cierre).
- Hoy `Movement` (frozen) tiene fecha, moneda, descripción y monto, sin identificador ni medio de pago. `get_movements` devuelve los movimientos ordenados por fecha, filtrados y recortados, así que la posición en el resultado no sirve como identificador.
- De `add-human-escalation` ya existen: `open_ticket(session, db, *, category, priority, reason)` (cliente de la sesión y confirmación del turno), la columna `details` (NULL hasta ahora) y la confirmación fija por cada ticket nuevo.
- Con el historial D2, en un turno posterior el modelo ya no ve los identificadores que devolvió `get_movements`: tiene que volver a llamarla.
- SQLite 3.54 trae las funciones JSON (`json_extract`).

## Goals / Non-Goals

**Goals:**
- Que el modelo solo elija *cuál* movimiento; todo lo que se guarda (cliente, datos del movimiento, categoría, prioridad) lo decide el código.
- Lo de seguridad probado sin la API y con comprobación por mutación.

**Non-Goals:**
- Medio de pago del movimiento, bloqueo de tarjetas, estado del reclamo.
- Cambios de esquema de la base.

## Decisions

### 1. Identificador del movimiento (decisión del usuario: hash corto)
- `movement_id(client_id, position) -> str` en `clients.py`: `"mov-" + hashlib.sha256(f"{client_id}:{position}".encode()).hexdigest()[:6]`, con `position` la posición del movimiento en el archivo (desde 0). Un test lo fija a un valor conocido (por ejemplo, el primer movimiento de Lucía es `mov-c61357`).
- **Elegida: hash de cliente y posición.** Pros: igual en cada llamada y en cada ejecución; distinto entre clientes, así que un identificador ajeno o viejo da "no encontrado" en vez de caer en otro movimiento propio; no revela datos. Contras: más código que la posición sola.
- `hashlib`, nunca `hash()`: `hash()` de un texto cambia entre ejecuciones (`PYTHONHASHSEED`), y la deduplicación en la base compara identificadores de ejecuciones distintas.
- Alternativas: la posición en el archivo como `mov-3` (simple, pero `mov-1` existe para cada cliente); la posición en el resultado de `get_movements` (cambia con el filtro y el límite); un `id` en `clientes.json` (modifica el material de la consigna).

### 2. Dónde vive el identificador
- **Elegida: campo `id` de `Movement`, calculado al cargar** en `_parse_client`, que tiene el id del cliente y la posición. `find_movement(client, movement_id) -> Movement | None` busca solo en `client.movements`. Pros: el identificador viaja con el movimiento y `get_movements` no cambia. Contras: los tests que construyen `Movement` a mano suman el campo.
- Alternativa: calcularlo en `tools.py` buscando la posición de cada movimiento devuelto. Contras: dos movimientos iguales (misma fecha, descripción y monto) no se distinguen por valor.
- Alternativa: el campo con valor por defecto `""`. Contras: permite un movimiento sin identificador.

### 3. La tool `report_unrecognized_movement`
- Parámetros: `movement_id` (string, obligatorio) y `reason` (string, opcional). Se ofrece solo con cliente identificado.
- Flujo: `movement_id` que no es texto o no está entre los movimientos del cliente de la sesión → `is_error` con `MOVEMENT_ERROR` (volver a llamar a `get_movements` y usar el identificador tal cual; si no aparece, ofrecer derivar como reclamo), sin ticket. Si ya hay ticket (decisión 5) → ese número. Si no → `open_ticket(..., category=CATEGORY_UNRECOGNIZED_MOVEMENT, priority=PRIORITY_HIGH, reason=..., details=...)`.
- `reason` ausente, vacío o que no es texto → `UNRECOGNIZED_MOVEMENT_REASON = "El cliente no reconoce este movimiento."`. Pros: el modelo no tiene que preguntar nada (lo que se corrigió en la derivación). Contras: el ticket puede quedar con un motivo genérico; los datos del movimiento ya dicen lo importante.
- Resultado: `{"ticket_number": "NIM-…", "already_created": false, "movement": {"date": "28/11/2026", "description": "…", "amount": "-$45.200,00"}}`, con los datos formateados para que el modelo confirme al cliente cuál reportó.
- Cualquier otro dato del input (`amount`, `description`, `client_id`, `priority`, `category`) se ignora.

### 4. Categoría y `details`
- `CATEGORY_UNRECOGNIZED_MOVEMENT = "movimiento_no_reconocido"` en `tickets.py`, **fuera de `ESCALATION_CATEGORIES`**: `escalate_to_human` la rechaza con el error de categoría que ya existe.
- `details`: `json.dumps({"movement_id": …, "date": "2026-11-28", "description": …, "amount": "-45200.00", "currency": "ARS"}, ensure_ascii=False)`, armado desde el `Movement`. **Elegida (decisión del usuario): JSON con datos crudos.** Pros: se procesa sin parsear texto (resumen, medición) y el monto es exacto. Alternativas: JSON formateado (hay que volver a parsearlo); texto libre (no se procesa).
- `create_ticket` y `open_ticket` suman `details: str | None = None`; `escalate_to_human` sigue sin pasarlo.

### 5. Un ticket por movimiento (decisión del usuario: consulta en la base)
- `find_ticket(connection, *, client_id, category, movement_id) -> str | None` en `tickets.py`: `SELECT number … WHERE client_id = ? AND category = ? AND json_extract(details, '$.movement_id') = ?`.
- Si existe, la tool devuelve ese número con `already_created: true` **sin llamar a `open_ticket`**, así no se anota en `new_tickets` ni aparece otra confirmación.
- **Elegida.** Pros: sobrevive a reinicios (un banco no quiere dos casos del mismo débito); compara solo el identificador, no el JSON entero. Contras: depende del formato de `details`; un cambio de orden en `clientes.json` cambia los identificadores.
- Alternativas: mapa en la sesión (como la derivación; no sobrevive a reinicios); columna `movement_id` (cambio de esquema); comparar el JSON entero (frágil ante el orden de las claves).
- Independiente de `session.ticket_number`: reportar un movimiento no cuenta como el ticket de la derivación, ni al revés.

### 6. Prompt (borradores; el usuario revisa el texto en la tarea del prompt)
- En "Cuentas del cliente": "Cada movimiento trae un identificador (mov-…): usalo solo para report_unrecognized_movement y nunca se lo muestres al cliente."
- Sección nueva "Movimientos no reconocidos":
  - "Si el cliente no reconoce un movimiento, buscalo con get_movements, aunque ya se lo hayas mostrado, y reportalo enseguida con report_unrecognized_movement. Si no queda claro cuál es, preguntale cuál antes de reportarlo; no pidas otros datos." (ajuste del usuario en la revisión del texto: sin pedir datos, pero un "no me acuerdo de este gasto" ambiguo no tiene que abrir un ticket de prioridad alta sobre el movimiento equivocado; la única pregunta permitida es cuál)
  - "Si es un gasto (no un ingreso), decile que, si se hizo con su tarjeta, la bloquee desde la app (Tarjetas > Bloquear) y llame al 0800-555-6462, de lunes a viernes de 8 a 20 h. Nunca digas que la bloqueaste." (ajuste del usuario: el modelo no sabe el medio de pago, así que le pasa la condición al cliente en vez de adivinarla; a un ingreso, como el sueldo, no le corresponde el consejo)
  - "Si ya reportaste el movimiento, no lo derives además con escalate_to_human: el número de gestión ya lo lleva a una persona."
  - "Si el movimiento no aparece entre los del cliente, decíselo y ofrecé derivarlo con escalate_to_human como reclamo."
- Supuesto para el README: el FAQ no trata los movimientos no reconocidos; aplicarles el consejo de pérdida o robo es una inferencia.

### 7. Correcciones después de las pruebas manuales (decisiones del usuario)
- **Un segundo `escalate_to_human` suma su motivo al ticket de la conversación.** Observado: después de un reporte, el cliente pidió una persona (se abrió `NIM-Y5D5A5`) y más tarde reclamó un cobro de Netflix que no estaba en sus movimientos; `escalate_to_human` devolvió `NIM-Y5D5A5` y el modelo dijo que el reclamo "quedó asociado a ese mismo número", pero Netflix no estaba en ningún lado de la base. Ahora `tickets.add_reason(connection, number, reason)` suma el motivo nuevo, pasado por `mask_sensitive`, después del anterior con `REASON_SEPARATOR` (un salto de línea); el resultado trae `"reason_added": true` y no hay confirmación nueva. El ticket conserva su primera categoría. Corrige la regla de un ticket por conversación de `add-human-escalation` (`DECISIONES.md` 1.26); por eso este change modifica también `human-escalation`.
  - Alternativa descartada: crear un ticket nuevo para el segundo pedido. Rompe la regla de un ticket por conversación, que evita duplicados cuando el modelo llama dos veces por lo mismo.
- **El resultado del reporte trae una nota para el modelo:** `REPORT_NOTE = "Este número ya lleva el caso a una persona del equipo; no uses escalate_to_human por este movimiento."`, en el reporte nuevo y en el repetido. Observado: con "además quiero hablar con una persona por esa compra", el modelo abrió un ticket de derivación aparte pese a la regla del prompt. La nota llega en el resultado de la tool, justo cuando el modelo decide qué hacer.

## Risks / Trade-offs

- [El modelo no vuelve a llamar a `get_movements` en un turno posterior e inventa un identificador] → El identificador inventado da error sin ticket; regla del prompt; prueba manual de ver los movimientos en un turno y reportar en el siguiente.
- [Colisión de dos identificadores del mismo cliente con 6 caracteres hexadecimales] → Improbable con pocos movimientos; un test verifica que no se repiten en `clientes.json`.
- [Reordenar o editar `clientes.json` cambia los identificadores] → Los datos son fijos; aceptado y documentado.
- [Límite a documentar en el cierre (pedido del usuario): el identificador depende de la posición en `clientes.json`] → Si el archivo cambia de orden o se inserta un movimiento en el medio, los ids se corren y un ticket viejo podría apuntar a otro movimiento. Un banco real tendría un id de origen (la opción D descartada).
- [Un movimiento que no figura en los datos va con prioridad normal] → Límite documentado; la prioridad alta queda para lo que el código pudo verificar.
- [El consejo de la tarjeta le llega también a un débito automático] → Es condicional ("si fue con tarjeta"); los datos no dicen el medio de pago.
- [Un DNI escrito por el cliente puede quedar en el motivo] → Mismo límite que en la derivación.
