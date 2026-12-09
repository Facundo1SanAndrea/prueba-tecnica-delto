# Proposal

## Why

La consigna pide "saber por qué escriben los clientes y si el asistente los pudo ayudar", y hoy no queda registro de nada: cada conversación se pierde al cerrar la terminal. Es la cuarta feature del cambio de alcance (`DECISIONES.md` 1.11). Medir sin guardar texto del cliente ni del asistente mantiene la regla de seguridad del proyecto.

## What Changes

- Cada turno deja una fila en una tabla nueva de `nimbo.db`: el día, un id de conversación al azar, si había cliente identificado y el resultado del turno. Lo que pasó en el turno va en una segunda tabla de eventos: tools usadas con una etiqueta fija, la primera sección del FAQ devuelta, la categoría del ticket y los tipos de datos sensibles detectados.
- El resultado del turno lo clasifica el código, en este orden: `error`, `derivado`, `con_datos`, `sin_informacion`, `sin_tools` ("respuesta sin consulta").
- Un comando deja una fila con un valor cerrado (`login_ok`, `login_fallido`, `logout`, `desconocido`), nunca su argumento, y queda fuera de los porcentajes.
- El id de conversación es al azar y cambia en cada `/login` exitoso y en cada `/logout`.
- Nunca se guarda texto: ni el mensaje, ni la respuesta, ni la búsqueda o el motivo que escribe el modelo, ni un nombre de tool inventado, ni el teléfono del `/login`.
- Si falla la escritura de la métrica, la respuesta al cliente sale igual.
- Comando nuevo `uv run nimbo-stats`: totales y porcentajes, en solo lectura y sin crear la base.

## Capabilities

### New Capabilities
- `conversation-metrics`: registro por turno, sin texto, de por qué escriben los clientes y si el asistente los pudo ayudar, y el reporte con totales.

### Modified Capabilities
- Ninguna: los comandos y las tools responden igual; lo que cambia es interno.

## Fuera de alcance

- Una pregunta de satisfacción al cliente ("con más tiempo"): "pudo ayudar" se aproxima con señales del código.
- Detectar que el modelo respondió "no tengo esa información" aunque el FAQ devolvió secciones: exigiría leer el texto (límite documentado).
- Filtros por fecha en `nimbo-stats`, gráficos o un tablero.
- La hora del turno: solo se guarda el día.
- Métricas por cliente: el id de conversación no identifica a nadie.

## Impact

- Código: `metrics.py` nuevo (tablas, clasificación y registro), `stats.py` nuevo (`nimbo-stats`), `tools.py` (etiqueta fija en `ToolOutcome`), `session.py` (id de conversación, tools del turno y qué hizo el comando), `agent.py` (`run_turn` anota las tools, `handle_message` escribe la fila), `tickets.py` (`connect` crea también las tablas de métricas), `pyproject.toml` (script `nimbo-stats`).
- Base: dos tablas nuevas en `nimbo.db`; `tickets` no cambia.
- Dependencias: ninguna nueva.
