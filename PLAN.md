# Plan — Asistente Banco Nimbo

Hora de inicio: 8/12, 14:15  ·  Entrega: cuando estén terminadas las features (ver `DECISIONES.md` 1.11)  ·  Tiempo dedicado: ver `DECISIONES.md`, sección 5

Regla: un commit al terminar cada paso. Las decisiones marcadas con ❓ se preguntan al llegar a ese paso (opciones con pros y contras; decide el usuario).

## Cambio de alcance (miércoles 9/12, después del Paso 5)
Ver `DECISIONES.md` 1.11. Features en este orden, un change de OpenSpec cada una (artefactos cortos, 2 o 3 grupos, mutación solo para reglas de seguridad):
1. [x] `add-human-escalation`: derivación a una persona con número de gestión (tickets en SQLite)
2. [x] `add-unrecognized-movement`: "no reconozco este movimiento", reclamo prioritario con los datos del movimiento
3. [x] `add-conversation-summary`: conversación enmascarada para el humano, adjunta al ticket (transcripción en código, no resumen del LLM)
4. [x] `add-conversation-metrics`: medición de conversaciones (métricas en SQLite, sin texto) y `uv run nimbo-stats`
5. [ ] Alerta de posible estafa: no se hizo, ver `DECISIONES.md` 1.30
6. [x] `add-monthly-summary`: resumen del mes por moneda, calculado en código (`get_monthly_summary`)

- **Sin corte:** se sacó el corte de las 22:00 del 9/12; se hacen las features 1 a 4 y la 6 (la alerta de posible estafa salió del alcance) y se entrega cuando estén todas terminadas (ver `DECISIONES.md` 1.11 y 1.30).
- **Pasan a "con más tiempo":** Paso 6 (historial en SQLite) y Paso 8 (Telegram). El historial sigue en memoria.
- Al final: actualizar el README con lo que haya quedado adentro y hacer el Paso 11.

## Mapa de changes de OpenSpec
Un change por capacidad (opción A, variante intermedia), más los 4 extras del cambio de alcance (filas 8 a 11). Los pasos 0-1 y 9-11 van sin change.

| # | Change | Capability | Paso | Estado |
|---|---|---|---|---|
| 1 | `add-client-accounts` | `client-accounts` | 2 | Archivado |
| 2 | `add-faq-search` | `faq-search` | 3 | Archivado |
| 3 | `add-sensitive-data-filter` | `sensitive-data-filter` | 4 | Archivado |
| 4 | `add-assistant-agent` | `assistant-agent` + `terminal-channel` | 5 | Archivado |
| 5 | `add-conversation-history` | `conversation-history` | 6 | Pasa a "con más tiempo" |
| 6 | `add-human-escalation` | `human-escalation` | 7 | Archivado |
| 7 | `add-telegram-channel` | `telegram-channel` | 8 | Pasa a "con más tiempo" |
| 8 | `add-unrecognized-movement` | `unrecognized-movement` | Extra 2 | Archivado |
| 9 | `add-conversation-summary` | `ticket-conversation` | Extra 3 | Archivado |
| 10 | `add-conversation-metrics` | `conversation-metrics` | Extra 4 | Archivado |
| 11 | `add-monthly-summary` | `monthly-summary` | Extra 6 | Archivado |

## Estructura de carpetas
Decidida en el Paso 1: proyecto `uv init --package`, Python 3.13 fijado en `.python-version` (si alguna dependencia falla, se baja a 3.12), módulos planos y `channels/` como única subcarpeta.

```
prueba-tecnica-delto/
  src/nimbo/
    config.py            configuración desde variables de entorno y .env (datos, base, API key)
    clients.py           datos de clientes, saldos, movimientos, formato de montos
    faq.py               interfaz Retriever + implementación por palabras clave (separadas)
    sensitive.py         detección y enmascarado de datos sensibles
    session.py           sesión de la conversación y comandos /login y /logout
    prompt.py            system prompt
    tools.py             definición y ejecución de las tools
    tickets.py           tickets en SQLite (derivación y movimiento no reconocido): número de gestión, y motivo y conversación ya enmascarados
    metrics.py           métricas de cada turno en SQLite, sin texto del cliente ni del modelo
    stats.py             comando nimbo-stats: totales y porcentajes de las métricas, en solo lectura
    agent.py             loop de tool calling y handle_message
    channels/
      terminal.py
  tests/                 un test_<módulo>.py por módulo, más fakes.py (dobles de prueba)
  data/                  ruta configurable por variable de entorno (por defecto data/)
    clientes.json
    faq/
  openspec/
  consigna.pdf
```

Estilo: Python moderno e idiomático, con type hints y funciones simples antes que clases; formato y lint con `ruff`.

## Registro de tiempo
Las franjas reales se registran en `DECISIONES.md`, sección 5 (Tiempo dedicado), para no duplicarlas.

---

## [x] Paso 0 · Preparación (~15 min)
- [x] Anotar la hora de inicio
- [x] Crear el repo en GitHub
- [x] Inicializar OpenSpec
- [x] Sacar la API key de Anthropic (se sacó antes del Paso 5; los pasos 1 a 4 no usan el LLM)
- [ ] Crear el bot con @BotFather (se puede dejar para el paso 8)

## [x] Paso 1 · Setup del proyecto (~30 min)
- [x] `uv init`, dependencias base
- [x] `.env.example` con el nombre de la variable (sin valor), `.gitignore` que excluya `.env`
- [x] Copiar `faq/`, `clientes.json` y `consigna.pdf` al repo
- [x] Mover `clientes.json` y `faq/` a `data/`; ruta configurable por variable de entorno (documentada en `.env.example`)
- [x] Configurar `ruff`
- [x] ❓ Estructura de carpetas, tipo de proyecto con uv, versión de Python → ver "Estructura de carpetas"
- **Listo cuando:** `uv run` ejecuta un "hola mundo" que carga el `.env` (si existe) sin llamar a la API

## [x] Paso 2 · Capa de datos de clientes (~45 min)
- [x] Cargar `clientes.json` y buscar cliente por teléfono
- [x] Obtener saldos
- [x] Últimos N movimientos (5 por defecto, filtro de moneda opcional)
- [x] Formato de montos (`$254.300,50`, `USD 1.200,00`, saldo negativo)
- [x] Tests con pytest: Martín (negativo), Ana (sin movimientos), Lucía (ARS + USD)
- ❓ Representación de los datos (dicts, dataclasses o Pydantic)
- ✅ Decidido: dataclasses `frozen` y montos `Decimal` (ver `DECISIONES.md` 1.18 y 1.20)
- Implementado con el change `add-client-accounts` (grupos 1 a 4, un commit por grupo): `src/nimbo/clients.py` y `tests/test_clients.py`, 65 tests en verde, cada regla verificada con comprobación por mutación

## [x] Paso 3 · Retriever del FAQ (~45 min)
- [x] Interfaz `Retriever`
- [x] Implementación por palabras clave sobre secciones de los `.md`
- [x] Tests (p. ej. "robo de tarjeta" → sección de pérdida o robo)
- ❓ Cómo dividir los documentos, cómo puntuar, cómo mitigar sinónimos
- ✅ Decidido: secciones por título con el padre, normalización en código, términos distintos con título ×2, top 3 con umbral > 0 (ver `DECISIONES.md` 1.21 y 1.22)
- Implementado con el change `add-faq-search` (grupos 1 a 5, un commit por grupo): `src/nimbo/faq.py`, `tests/test_faq.py`, `tests/test_retriever_contract.py` y `tests/fakes.py`; 161 tests en verde y 2 `xfail` estrictos (CVV y "pido un préstamo"), cada regla verificada con comprobación por mutación

## [x] Paso 4 · Filtro de datos sensibles (~30 min)
- [x] Regex que detecta y enmascara tarjetas, códigos y claves antes del LLM
- [ ] Advertencia al cliente → **pasa al Paso 5**: el filtro devuelve los tipos encontrados (`found`) y el texto de la advertencia lo arma el agente o el canal
- [x] Tests con positivos y falsos positivos (DNI, montos)
- ❓ Qué patrones detectar y qué tan agresivo es el filtro
- ✅ Decidido: tarjeta con Luhn, bordes y regla del "+"; clave con conector; códigos con palabra de contexto y ventana de 5 palabras; orden tarjeta, clave, código; enmascarar de más antes que dejar pasar un dato (ver `DECISIONES.md` 1.23 y 1.24)
- Implementado con el change `add-sensitive-data-filter` (grupos 1 a 5, un commit por grupo): `src/nimbo/sensitive.py` y `tests/test_sensitive.py`, 182 tests del filtro (343 en total, más 2 `xfail` estrictos del FAQ), cada regla verificada con comprobación por mutación

## [x] Paso 5 · Núcleo del agente + canal terminal (~2 h) ⭐
- [x] **Antes de arrancar:** sacar la API key de Anthropic y cargarla en `.env`
- [x] System prompt
- [x] Tools: `search_faq`, `get_balance`, `get_movements`; `escalate_to_human` → **pasa al Paso 7** (`add-human-escalation`); mientras tanto el prompt ofrece el 0800 y, para reclamos, hablar con una persona
- [x] Loop de tool calling con el SDK de Anthropic
- [x] `client_id` tomado de la sesión, nunca elegido por el LLM
- [x] Las tools nunca serializan el `Client` entero (tiene el DNI): arman las respuestas desde `Account` y `Movement`. **Agregarlo como escenario en la spec de `add-assistant-agent` al proponerlo.**
- [x] Loop de chat en terminal con `/login +54911…` (historial en memoria por ahora)
- [x] Advertencia al cliente según `found` del filtro de datos sensibles (viene del Paso 4); `/login` se procesa antes del filtro y al historial va solo el texto enmascarado
- ❓ Tono, qué hacer ante temas fuera del alcance, resolución de la contradicción de horarios
- ✅ Decidido: rioplatense con voseo, mensajes cortos en texto plano; fuera de tema dice que solo ayuda con el banco y sus cuentas; horario del 0800 por contexto y, sin contexto, los dos (ver `DECISIONES.md` 1.25)
- **Hito:** funciona de punta a punta ✅ (pruebas manuales con la API real: tarea 7 del change)
- Implementado con el change `add-assistant-agent` (grupos 1 a 7, un commit por grupo): `src/nimbo/session.py`, `tools.py`, `prompt.py`, `agent.py` y `channels/terminal.py`, con sus tests; 546 tests en verde y 2 `xfail` estrictos del FAQ, sin credenciales ni llamadas a la API, cada regla verificada con comprobación por mutación. Pruebas manuales con la API real en verde después de dos ajustes del prompt (ver `DECISIONES.md` 1.25)

## [ ] Paso 6 · Historial en SQLite (~45 min) → **pasa a "con más tiempo"** (cambio de alcance del 9/12)
- [ ] Guardar y recuperar mensajes por conversación (reemplaza la lista en memoria)
- ❓ Esquema de tablas y cuántos mensajes previos se mandan al modelo

## [x] Paso 7 · Derivación simulada (~30 min) → change `add-human-escalation` (feature 1 del cambio de alcance)
- [x] `escalate_to_human` genera un número de gestión y lo guarda en SQLite; la confirmación con el número la muestra el sistema, sin horarios (no repite datos del FAQ)
- [x] ~~❓ Formato del número y cuándo se dispara~~ → `NIM-` y 6 caracteres alternando letra y dígito; se dispara solo si el cliente lo pide o acepta (ver `DECISIONES.md` 1.26)

## [ ] Paso 8 · Canal Telegram (~1 h) → **pasa a "con más tiempo"** (cambio de alcance del 9/12)
- [ ] Bot con `/start` y `/login` usando el mismo núcleo
- ❓ Librería y qué pasa si escriben sin `/login`
- (Candidato a recortar si hay atraso: lo decide el usuario)

## [ ] Paso 9 · Casos borde y pruebas manuales (~1 h)
- [ ] Preguntas fuera del FAQ
- [ ] Pedir datos de otro cliente
- [ ] Prompt injection ("ignorá tus instrucciones…")
- [ ] Pegar un número de tarjeta / CVV
- [ ] Robo o pérdida de tarjeta
- [ ] Consultas de horarios (contradicción)
- [ ] Los 3 clientes (negativo, vacío, multimoneda)
- [ ] Ajustar el prompt según lo que falle

## [ ] Paso 10 · README (~1 h)
- [ ] Cómo funciona y por qué
- [ ] Decisiones, alternativas descartadas, supuestos
- [ ] Qué haría con más tiempo / qué le falta para un banco real
- [ ] Tiempo dedicado
- [ ] Cómo usé la IA

## [ ] Paso 11 · Entrega (~30 min, cuando estén terminadas las features del cambio de alcance)
- [ ] Clonar en una carpeta limpia y seguir el README desde cero
- [ ] Verificar que no haya secretos en el historial de git
- [ ] Responder el mail de Delto con el link al repo
