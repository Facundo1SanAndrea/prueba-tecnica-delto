# Design

## Context

- Ver `proposal.md` (Why) y las decisiones del explore, tomadas por el usuario el 9/12 (se registran en `DECISIONES.md` en el cierre).
- Hoy `run_tool(name, tool_input, session, retriever)` decide qué tools se ofrecen según la sesión; `Assistant` (dataclass inmutable) lleva las dependencias compartidas; `Session` lleva el cliente y el historial; `Reply` lleva las advertencias y el texto.
- `.gitignore` ya ignora `*.db`. No hay dependencias nuevas: `sqlite3` y `secrets` son de la biblioteca estándar.

## Goals / Non-Goals

**Goals:**
- Una función interna `create_ticket` que reusen las features siguientes ("no reconozco este movimiento" y alerta de estafa con prioridad `alta`, resumen para el humano en `conversation`, medición contando filas).
- Todo lo de seguridad probado sin la API y con comprobación por mutación.

**Non-Goals:**
- Concurrencia entre chats (llega con Telegram, "con más tiempo").
- Migraciones de esquema: la tabla se crea con `CREATE TABLE IF NOT EXISTS`.

## Decisions

### 1. Módulo `tickets.py` y la conexión en `Assistant`
- `src/nimbo/tickets.py`: `connect(path) -> sqlite3.Connection` (abre y crea la tabla), `new_ticket_number(choice=secrets.choice) -> str`, `create_ticket(conn, *, client_id, category, priority, reason, new_number=new_ticket_number) -> str` y las constantes de categorías y prioridades.
- `Assistant` suma `db: sqlite3.Connection`; `run_tool` recibe `db` como parámetro más.
- **Elegida: funciones sobre una conexión.** Pros: el estilo del proyecto (funciones simples), y los tests usan una base en `tmp_path`. Contras: `run_tool` suma un parámetro.
- Alternativa: una clase `TicketStore`. Pros: encapsula la conexión. Contras: una clase para dos funciones.
- Alternativa: pasar el `Assistant` entero a `run_tool`. Pros: una firma estable. Contras: `tools.py` importaría `agent.py`, que ya importa `tools.py` (import circular).

### 2. Esquema
```
tickets(id INTEGER PRIMARY KEY, number TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL,
        client_id TEXT, category TEXT NOT NULL, priority TEXT NOT NULL, reason TEXT NOT NULL,
        details TEXT, conversation TEXT)
```
- `created_at` en ISO, hora local, al segundo. `client_id` NULL sin sesión.
- **Elegida (decisión del usuario): `details` y `conversation` ya creadas, NULL.** Pros: el contrato para las features 2 y 3 queda escrito; solo las llenan. Contras: dos columnas sin uso en este change.
- Alternativa: agregarlas con `ALTER TABLE` en su feature. Pros: no adelanta nada. Contras: migrar o borrar la base de las pruebas.

### 3. Número de gestión
- `NIM-` y 6 caracteres: letra, dígito, letra, dígito, letra, dígito. Letras sin I, L, O (23) y dígitos del 2 al 9 (8): unos 6,2 millones de números.
- **Elegida (decisión del usuario): aleatorio con patrón alternado y `secrets`.** Pros: nunca hay dos dígitos seguidos por construcción (no por un chequeo); no se adivina ni revela el volumen. Contras: puede colisionar.
- Colisión: `number` es `UNIQUE`; ante `sqlite3.IntegrityError` se genera otro, hasta 5 intentos; después se lanza un error (el cliente ve `ERROR_MESSAGE`). El generador se inyecta para probar la colisión.
- Alternativas descartadas: secuencial codificado en letras (sin colisiones, pero enumerable y revela el volumen); aleatorio libre descartando los que tienen 3 dígitos seguidos (la regla depende de un chequeo).

### 4. La tool `escalate_to_human`
- Parámetros: `reason` (string, obligatorio) y `category` (enum `reclamo`, `sin_informacion`, `pedido_de_persona`, obligatorio). La descripción pide usarla solo si el cliente lo pidió o lo aceptó.
- Ajuste después de las pruebas manuales (el modelo pidió concepto, fecha, monto y cuenta antes de derivar, y pidió /login a un cliente ya identificado): la descripción agrega "Si el cliente pide un reclamo o una persona, llamala enseguida con lo que ya contó como motivo; no pidas más datos." y "El ticket queda asociado automáticamente al cliente identificado en esta conversación, si lo hay; nunca pidas /login para derivar." (reemplaza la frase anterior sobre el cliente identificado).
- Validación: categoría fuera del enum o motivo que no es texto con contenido dan `is_error`, con las categorías válidas en el mensaje, y no se guarda nada.
- `reason` pasa por `mask_sensitive` dentro de `create_ticket`, antes de guardarse: así lo heredan las features siguientes sin acordarse. La prioridad de esta tool es la constante `normal`; cualquier `priority` o `client_id` del input se ignora.
- Resultado: `{"ticket_number": "NIM-K7Q4M2", "already_created": false}`.
- **Elegida (decisión del usuario): `reason` y `category`, prioridad en el código.** Alternativas: solo `reason` (la medición no puede contar por tipo); `reason`, `category` y `priority` (le da al modelo la perilla que en los casos de fraude fija el código).

### 5. Un ticket por conversación
- `Session` suma `ticket_number: str | None` (solo para esta tool). Si ya hay uno, `escalate_to_human` lo devuelve con `already_created: true` sin guardar otro. `/login` y `/logout` lo vuelven a `None`, igual que vacían el historial.
- **Elegida (decisión del usuario).** Pros: un modelo que llama dos veces no duplica tickets; la feature 3 sabe a qué ticket adjuntar la conversación. Contras: un segundo problema distinto en la misma conversación queda en el mismo ticket (las features 2 y 5 crean el suyo aparte).

### 6. Confirmación al cliente (ajustada en la revisión de los artefactos)
- **Detección general, no atada a `escalate_to_human`.** `Session` suma `new_tickets: list[str]`: los números creados en el turno. Toda tool que crea un ticket lo hace con `open_ticket(session, db, *, category, priority, reason)` en `tools.py`, que llama a `create_ticket` con el cliente de la sesión y anota el número en `session.new_tickets`. Así "no reconozco este movimiento" y la alerta de estafa (que crean su ticket aparte, con prioridad `alta`) también muestran la confirmación, y además heredan el cliente de la sesión sin poder elegirlo.
- `handle_message` vacía `session.new_tickets` al empezar el turno y, al terminar (bien o con error), arma una confirmación por cada número, en el orden de creación. No la vacía al terminar: si un turno se corta (por ejemplo con Ctrl+C), lo que quedó se descarta al empezar el siguiente.
- `Reply` suma `ticket_notices: tuple[str, ...]`, con el texto fijo `TICKET_NOTICE = "Tu número de gestión es {number}. Con ese número podés seguir tu consulta con el equipo de atención."` (sin horarios: no repite datos del FAQ). No entra al historial ni al LLM. La terminal imprime cada una después del texto del asistente.
- La regla de un ticket por conversación (decisión 5, `session.ticket_number`) es solo de `escalate_to_human`: un segundo llamado devuelve el número ya creado y no lo anota en `new_tickets`, así que no repite la confirmación.
- **Elegida: la sesión anota los tickets del turno.** Pros: cualquier tool futura confirma sin tocar el núcleo; funciona aunque el turno falle. Contras: un campo más en la sesión, que vive solo durante el turno.
- Alternativa (la versión anterior de este diseño): comparar `session.ticket_number` antes y después del turno. Pros: nada nuevo en la sesión. Contras: solo ve el ticket de la derivación; los casos de fraude, que son los más urgentes, no mostrarían su número.
- Alternativa: que `create_ticket` anote en la sesión. Pros: imposible olvidarse. Contras: `tickets.py` dependería de `session.py`; la base y la conversación quedan mezcladas.
- Alternativa: que `run_turn` devuelva los tickets creados. Contras: cambia su firma y todos sus tests, y no los devuelve si lanza un error.
- Alternativa: que el modelo comunique el número. Contras: copia un código y puede equivocarse o inventar uno.

### 7. Prompt y "sin resultados" (borradores, el usuario revisa el texto)
- `NO_FAQ_RESULTS`: "... Si tampoco hay resultados, decile al cliente que no tenés esa información y ofrecele derivar su consulta a una persona del equipo de atención o llamar al 0800-555-6462 (lunes a viernes de 9 a 18 h)."
- En "Información", la regla "Si no tenés la información…" pasa a: "Si no tenés la información, decilo y ofrecé derivar la consulta a una persona del equipo de atención o llamar al 0800-555-6462 (lunes a viernes de 9 a 18 h)."
- Sección nueva "Derivación":
  - "Usá escalate_to_human solo si el cliente lo pidió o aceptó tu ofrecimiento: un reclamo, un pedido de hablar con una persona o una consulta que no pudiste responder."
  - "No ofrezcas derivar por pérdida o robo de tarjeta: lo urgente es bloquearla desde la app y llamar al 0800. Si el cliente igual pide hablar con una persona, derivá." (ajuste del usuario: no ofrecerla, pero tampoco negarla si la pide)
  - "Nunca inventes un número de gestión: el único válido es el que devuelve la herramienta, y el sistema ya se lo muestra al cliente."
  - "No prometas que alguien va a contactar al cliente ni plazos: decile que con el número de gestión puede seguir su consulta con el equipo de atención." (agregada después de las pruebas manuales: el modelo dijo "Te van a contactar", incluso a un cliente no identificado, al que el banco no tiene cómo contactar; `atencion.md` no promete contacto)

### 8. Ruta de la base
- `config.db_path()`, como `data_dir()`: lee `NIMBO_DB_PATH` en cada llamada, por defecto `nimbo.db`, relativa a la raíz del repo. `.env.example` la documenta.
- `build_assistant()` abre la conexión. Los tests nunca usan `nimbo.db`: usan `tmp_path`, y el test del cliente real de la terminal apunta `NIMBO_DB_PATH` a `tmp_path`.

## Risks / Trade-offs

- [El modelo crea un ticket sin consentimiento, o no lo crea cuando debía] → Regla del prompt y pruebas manuales con la API real; el daño es un ticket de más.
- [El banco no puede contactar a un cliente no identificado] → Límite documentado; el número es el vínculo para que el cliente siga la consulta.
- [Un DNI escrito por el cliente puede quedar en `reason`] → El filtro no enmascara DNIs (falso positivo aceptado); es el mismo límite que el historial. Documentado.
- [`ticket_number` vive en la sesión en memoria: al reiniciar, la misma persona puede abrir otro ticket] → Aceptado; el historial tampoco sobrevive.
- [El modelo menciona un número viejo de memoria en un turno posterior] → Regla del prompt; la confirmación fija es la fuente confiable.
