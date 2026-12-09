# Design

## Context

- Ver `proposal.md`. Las decisiones del explore las tomó el usuario el 9/12 (se registran en `DECISIONES.md` en el cierre).
- `session.history` guarda solo texto (D2): el mensaje del cliente ya enmascarado y la respuesta final del asistente. Un turno que falla no entra; `/login` y `/logout` lo vacían.
- Cuando una tool crea un ticket, el mensaje del turno actual vive solo en la lista `messages` de `run_turn`: todavía no está en el historial.
- Todos los tickets pasan por `open_ticket` (cliente de la sesión y confirmación); la segunda derivación pasa por `add_reason`; el reporte repetido devuelve el número sin `open_ticket`.

## Goals / Non-Goals

**Goals:**
- Transcripción determinista, armada en código, que se prueba sin la API.
- Nunca un dato sin enmascarar en el ticket, ni texto de antes de un `/login`.

**Non-Goals:**
- Resumen por LLM, tope por mensaje, turnos anteriores al `/login`.

## Decisions

### 1. Transcripción en código (decisión del usuario)
- **Elegida.** Pros: exacta, sin costo ni fallas nuevas, se prueba con valores exactos, hereda el enmascarado. Contras: más larga que un resumen.
- Alternativa: resumen escrito por el LLM. Pros: corto. Contras: puede inventar u omitir justo en un caso de fraude, un pedido más a la API por ticket, un camino de error nuevo, y puede reescribir un dato con otras palabras que el filtro no detecta. Pasa a "con más tiempo", como campo aparte que nunca reemplace la transcripción.

### 2. El mensaje del turno actual (decisión del usuario: `Session.current_message`)
- `Session` suma `current_message: str | None`. `handle_message` lo vacía al empezar el turno, junto con `new_tickets`, y lo asigna con `filtered.text` (ya enmascarado) justo antes de `run_turn`. Un comando no lo asigna.
- **Elegida.** Pros: la conversación se guarda en el mismo `INSERT` que el ticket; funciona aunque el turno falle después; mismo patrón que `new_tickets`. Contras: un campo más en la sesión.
- Alternativas: completar la conversación con un `UPDATE` al terminar el turno (incluye la respuesta final, pero un Ctrl+C a mitad de turno la deja vacía); pasar `messages` a `run_tool` (cambia su firma y trae bloques de tools y thinking).

### 3. Dónde se arma
- `conversation_text(history, current_message) -> str | None` en `session.py`, función pura: lee el historial (texto por D2) y el mensaje actual; devuelve `None` si no hay nada. `ROLE_LABELS = {"user": "Cliente", "assistant": "Asistente"}`, `MAX_TRANSCRIPT_TURNS = 10`, `OMITTED_MARK = "[se omitieron {count} mensajes anteriores]"`.
- `open_ticket` la arma con `session.history` y `session.current_message` y la pasa a `create_ticket(..., conversation=...)`. `_escalate` la pasa también a `add_reason(..., conversation=...)`.
- **Elegida: en `session.py`**, junto a lo que lee. Alternativa: en `tickets.py` (no debería conocer la forma del historial de la sesión).

### 4. Formato y tope (decisiones del usuario)
- Cada mensaje: `"Cliente: …"` o `"Asistente: …"`; mensajes separados por una línea en blanco, así un mensaje de varias líneas no se confunde con otro.
- Tope: los últimos 10 turnos del historial (20 mensajes) más el mensaje actual, que entra siempre; si se recortó, la primera línea es la marca con la cantidad de mensajes omitidos. Un mensaje nunca se corta (una máscara partida, como "[TARJETA OC", no se entendería).
- Sin tope por mensaje: un mensaje muy largo entra entero (límite anotado).

### 5. Enmascarado al guardar (decisión del usuario)
- `create_ticket` y `add_reason` pasan `conversation` por `mask_sensitive`, como ya hacen con `reason`. Hoy es redundante (el historial ya está enmascarado), pero si algo mete texto crudo en la sesión, el ticket sigue protegido, y lo heredan todas las tools. Costo: un falso positivo posible sobre una respuesta del asistente.

### 6. Actualización (decisiones del usuario)
- Segunda derivación: `add_reason(connection, number, reason, conversation)` reemplaza la conversación por la actual. Por qué: el motivo nuevo sin su contexto es justo lo que se corrigió. Costo: con el tope, puede perderse el principio de la conversación original.
- Reporte repetido: no se toca (puede venir de otra ejecución, con otra conversación; el caso no cambió).

### 7. Corte del `/login` (decisión del usuario)
- La transcripción sale solo de `session.history`, que `/login` y `/logout` vacían: lo dicho antes nunca llega al ticket. Límite: si alguien consultó sin identificarse y después hizo `/login` y reclamó, el humano no ve lo previo.

## Risks / Trade-offs

- [Un mensaje enorme agranda la columna] → Sin tope por mensaje; límite documentado.
- [El reemplazo con `add_reason` pierde el principio con más de 10 turnos] → Aceptado; la marca de recorte lo avisa.
- [Falso positivo del filtro sobre una respuesta del asistente] → Enmascarar de más es barato (mismo criterio que el filtro).
- [Un DNI escrito por el cliente queda en la conversación] → Mismo límite que el motivo y el historial.
