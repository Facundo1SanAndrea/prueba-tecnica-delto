# Challenge Delto — Asistente para Banco Nimbo

## Contexto
Prueba técnica (Trainee/Junior) de Delto, empresa que hace asistentes conversacionales para bancos y fintechs.
Hay que construir un asistente conversacional para **Banco Nimbo** (banco ficticio). La consigna completa está en `consigna.pdf`.

**Requisitos obligatorios**
1. Responder preguntas de clientes con la información de `faq/` (atencion.md, tarjetas.md, transferencias.md, seguridad.md).
2. Consultar saldo y últimos movimientos de un cliente con los datos de `clientes.json` (3 clientes ficticios).

**Entrega**
- Repo de GitHub con el código y lo necesario para correrlo.
- Documento (README) en español con: cómo funciona y por qué, decisiones, alternativas descartadas, supuestos; qué agregaría con más tiempo y qué le falta para un banco real; tiempo dedicado; cómo se usó la IA.
- Se responde el mail de Delto con el link. **Fecha: cuando estén terminadas las features que quedaron en alcance** (Delto no fijó fecha; el "miércoles 9/12 antes de las 17 h" y después el "jueves 10/12 a la mañana" eran propios y se sacaron para sumar los extras; la alerta de posible estafa salió del alcance; ver `DECISIONES.md` 1.11 y 1.30).
- Después hay una charla de 1 hora para recorrer la solución: el usuario tiene que entender y poder defender cada línea.

## Cómo trabajar (reglas del usuario, MUY importantes)
- **Claude Code escribe el código; el usuario revisa todo.** Después de cada cambio, explicar qué hizo y por qué, para que el usuario pueda revisarlo y defenderlo en la charla.
- **Las decisiones de diseño siguen siendo del usuario.** Ante cualquier decisión, presentar **opciones con pros y contras**, recomendar si se pide, y esperar su elección. No dar nada por sentado: ante una duda, preguntar antes de hacer.
- Si hay algo dentro del alcance que el usuario no está viendo, señalarlo y preguntar.
- Implementar de a un paso del `PLAN.md` (o un change de OpenSpec) por vez y **frenar para que el usuario revise** antes de seguir. Un commit por paso.
- Si el usuario pregunta "¿por qué hiciste esto?", explicar en detalle: el objetivo es que entienda cada línea.
- Escribir tests que realmente fallen si se rompe el comportamiento (no tests triviales).
- Nunca commitear secretos ni API keys (usar `.env` + `.env.example`).
- Hablar en español (rioplatense). Código en inglés.
- **Estilo:** Python moderno e idiomático. Módulos planos, type hints, funciones simples antes que clases, sin capas ni patrones heredados de .NET. Formato y lint con `ruff`.
- **Antes de ejecutar cualquier comando**, mostrar cuáles se van a correr y esperar el OK del usuario.
- Seguir `PLAN.md` y actualizar los checkboxes y las decisiones a medida que se toman. Anotar el tiempo en el registro de `PLAN.md`.

## Uso de OpenSpec
- OpenSpec ya está inicializado (`openspec/`). Flujo: `/opsx:explore` → `/opsx:propose` → `/opsx:apply` → `/opsx:archive`.
- `/opsx:apply` **se puede usar para implementar**, pero revisando cada tarea con el usuario.
- Cada change agrega una **capacidad** del sistema, descrita con escenarios WHEN/THEN (los casos borde de abajo encajan casi uno a uno).
- Pasos sin change (no agregan comportamiento): setup (pasos 0-1), pruebas manuales, README y entrega (pasos 9-11).
- **Decidido: 7 changes, variante intermedia** (agente + terminal juntos; historial aparte, después). En orden, más los 4 extras del cambio de alcance (filas 8 a 11):

| # | Change | Capability | Paso del `PLAN.md` | Estado |
|---|---|---|---|---|
| 1 | `add-client-accounts` | `client-accounts` | 2 | Archivado |
| 2 | `add-faq-search` | `faq-search` | 3 | Archivado |
| 3 | `add-sensitive-data-filter` | `sensitive-data-filter` | 4 | Archivado |
| 4 | `add-assistant-agent` | `assistant-agent` + `terminal-channel` (historial en memoria) | 5 | Archivado |
| 5 | `add-conversation-history` | `conversation-history` (reemplaza la lista en memoria por SQLite) | 6 | Pasa a "con más tiempo" (1.11) |
| 6 | `add-human-escalation` | `human-escalation` (tickets en SQLite) | 7 | Archivado |
| 7 | `add-telegram-channel` | `telegram-channel` | 8 | Pasa a "con más tiempo" (1.11) |
| 8 | `add-unrecognized-movement` | `unrecognized-movement` | Extra (1.11) | Archivado |
| 9 | `add-conversation-summary` | `ticket-conversation` | Extra (1.11) | Archivado |
| 10 | `add-conversation-metrics` | `conversation-metrics` (`uv run nimbo-stats`) | Extra (1.11) | Archivado |
| 11 | `add-monthly-summary` | `monthly-summary` | Extra (1.11) | Archivado |

Después de `add-human-escalation` siguen los extras del cambio de alcance (`DECISIONES.md` 1.11), un change por feature: "no reconozco este movimiento", resumen de la conversación en el ticket, medición de conversaciones y resumen del mes. La alerta de posible estafa salió del alcance (`DECISIONES.md` 1.30).

- `openspec/config.yaml` tiene un `context` mínimo (solo restricciones que no se deducen del código; las decisiones de cada feature van en el `design.md` de su change) y rules para `proposal` (fuera de alcance), `design` (alternativas con pros y contras) y `tasks` (pasos chicos y revisables, tests con pytest).

## Decisiones ya tomadas
| Tema | Decisión |
|---|---|
| Lenguaje / dependencias | Python + **uv** |
| LLM | Claude **Haiku**, con el **SDK de Anthropic directo** (loop propio de tool calling, sin frameworks) |
| Canales | **Terminal**. Telegram pasa a "con más tiempo" (ver `DECISIONES.md` 1.11); el núcleo (`handle_message`) no sabe de canales, así que otro canal lo reusa |
| Identificación del cliente | Comando `/login +54911…` con un teléfono de `clientes.json` |
| Seguridad de datos de clientes | El `client_id` sale de la sesión; **no** es un parámetro de las tools que el LLM pueda elegir |
| Historial de conversación | **En memoria**, solo texto enmascarado. El historial en SQLite pasa a "con más tiempo" (ver `DECISIONES.md` 1.11); tickets y métricas sí van en SQLite (`nimbo.db`) |
| Datos sensibles (tarjeta, CVV, códigos) | **Filtro con regex antes del LLM**: enmascara y advierte |
| FAQ | **Opción B**: tool `search_faq(query)` sobre una interfaz `Retriever` intercambiable; hoy implementación por palabras clave sobre secciones de los `.md`; a futuro se reemplaza por embeddings/híbrida sin tocar el agente |
| Sin respuesta en el FAQ o reclamo | **Derivación mínima simulada** (`escalate_to_human`) con número de gestión |
| Movimientos | Últimos **5** por defecto; el cliente puede pedir más o filtrar por moneda |
| Contradicción de horarios del 0800 | **Por contexto:** pérdida o robo de tarjeta, L–V de 8 a 20 h (`tarjetas.md`); atención general, L–V de 9 a 18 h (`atencion.md`); sin contexto, los dos, cada uno con lo suyo. Es un supuesto no confirmado y va al README (ver `DECISIONES.md` 1.21 y 1.25) |
| Tests | **pytest**, sin llamar a la API: datos, retriever, filtro, tools, tickets y métricas, y también el agente, con un LLM falso (`FakeLLM`) que devuelve respuestas guionadas |
| Extras opcionales de la consigna | Ampliado el miércoles 9/12, en este orden: derivación con número de gestión, "no reconozco este movimiento", resumen de la conversación para el humano en el ticket, medición de conversaciones y resumen del mes; la alerta de posible estafa salió del alcance (ver `DECISIONES.md` 1.30). Sin corte: se entrega cuando estén todas. Tickets y métricas en un SQLite chico (`sqlite3`); historial en SQLite y Telegram pasan a "con más tiempo" (ver `DECISIONES.md` 1.11) |
| Idioma | Código en inglés, README en español |
| Quién escribe el código | **Claude Code escribe, el usuario revisa todo** y decide el diseño |
| OpenSpec | Opción A: un change por capacidad, acotado (ver "Uso de OpenSpec") |

Alternativas descartadas (para el README): todo el FAQ en el system prompt (no escala); RAG con embeddings (Anthropic no tiene API de embeddings, implicaría otra key o PyTorch, y es sobreingeniería para 4 documentos); LangChain/PydanticAI (más magia y dependencias); web/React (más tiempo de frontend).

## Detalles del material a tener en cuenta ("trampas")
- **Horarios contradictorios:** `atencion.md` dice que el 0800-555-6462 atiende L–V de 9 a 18 h; `tarjetas.md` dice que el mismo número atiende L–V de 8 a 20 h para pérdida/robo. Sucursales: L–V 10 a 15 h.
- **Información que no está en el FAQ** (tasas, préstamos, abrir cuentas…): el asistente nunca inventa; dice que no tiene la información y ofrece derivar.
- **Seguridad:** el asistente nunca pide clave de home banking, CVV, código de token/SMS ni el número completo de la tarjeta. Si el cliente los comparte, advertir.
- **Reclamos:** según el FAQ se derivan a una persona con número de gestión.
- **Transferencias:** si no llegó, esperar 2 horas hábiles antes de reclamar.
- **Casos borde de clientes:** Martín Sosa (c-002) tiene saldo **negativo** en cuenta corriente; Ana Paz (c-003) tiene saldo 0 y **ningún movimiento**; Lucía Ferreyra (c-001) tiene cuentas en **ARS y USD**.
- Banco de estilo argentino: formatear montos como `$254.300,50` y `USD 1.200,00`.
- Probar intentos de ver datos de otro cliente y prompt injection.

## Checklist de revisión del usuario (puntos de mayor riesgo)
- `client_id` sale de la sesión y nunca es parámetro de una tool.
- El filtro de datos sensibles y sus falsos positivos (DNI, montos).
- Los tests fallan si se rompe el comportamiento.
- Sin secretos en el repo ni en el historial de git.
- El README cuenta con honestidad cómo se usó la IA: Claude Code escribió el código; el usuario tomó las decisiones de diseño y revisó.

## Estado actual
Ver `PLAN.md`. Pasos 0 a 5 y 7 hechos: lo obligatorio de la consigna (FAQ, saldos y movimientos) funciona en la terminal y está probado con la API real, y la derivación a una persona (`add-human-escalation`) está archivada. "No reconozco este movimiento" (`add-unrecognized-movement`) está archivado. La conversación enmascarada en cada ticket (`add-conversation-summary`) está archivada. La medición de conversaciones (`add-conversation-metrics`, con `uv run nimbo-stats`) está archivada. El resumen del mes (`add-monthly-summary`, tool `get_monthly_summary`) está archivado. Con eso quedan todas las features en alcance. El README tiene un primer borrador que se actualiza al final. Después: los pasos 9 a 11 (casos borde, README y entrega).
