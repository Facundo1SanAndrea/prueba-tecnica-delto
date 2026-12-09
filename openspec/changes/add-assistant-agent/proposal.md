# Proposal

## Why

Las piezas sin LLM ya están: datos de clientes (`client-accounts`), búsqueda en el FAQ (`faq-search`) y filtro de datos sensibles (`sensitive-data-filter`). Falta lo que las une y cumple la consigna: un asistente que conversa con el cliente, responde con el FAQ y consulta saldos y movimientos del cliente identificado, sin inventar y sin poder ver datos de otro cliente. Las decisiones de base están en `DECISIONES.md` 1.25 y no se reabren acá.

## What Changes

- Un núcleo compartido por los canales que recibe cada mensaje del cliente: primero los comandos (`/login`, `/logout`), después el filtro de datos sensibles y por último el agente. El canal solo pasa el texto y muestra la respuesta.
- Sesión por conversación: cliente identificado (o ninguno) e historial en memoria con solo el texto de cada turno.
- `/login +54911…` identifica al cliente por teléfono; `/logout` cierra la sesión. Los dos vacían el historial. Un teléfono que no existe da un mensaje con el formato esperado, sin pistas de teléfonos válidos.
- Advertencia fija por tipo de dato sensible encontrado (tarjeta, código, clave), antes de la respuesta del asistente. El LLM recibe solo el texto enmascarado.
- Agente con Claude Haiku (`claude-haiku-5-5`) y loop propio de tool calling, como máximo 5 rondas por mensaje. Si la API falla, se pasa del límite o la respuesta no sirve, el cliente ve un mensaje fijo y amable, sin el error; el error técnico va a stderr sin el texto del cliente.
- Tools: `search_faq` siempre; `get_balance` y `get_movements` solo con un cliente identificado. El cliente sale de la sesión, nunca de un parámetro. Respuestas en JSON con montos (`$254.300,50`, `USD 1.200,00`) y fechas (`28/11/2026`) ya formateados, sin DNI ni teléfono.
- System prompt fijo, en español rioplatense: no inventar, reglas de `seguridad.md`, pérdida o robo, horario del 0800, cómo identificarse y cómo contactar al banco cuando el asistente no tiene la respuesta.
- Canal de terminal: un loop de chat que usa el núcleo. Sin API key, el programa avisa qué falta y termina.
- Tests sin la API, con un cliente LLM falso de respuestas guionadas y el `FakeRetriever`.

## Capabilities

### New Capabilities
- `assistant-agent`: el núcleo conversacional compartido por los canales: comandos y sesión, advertencia de datos sensibles, tools con el cliente de la sesión, loop de tool calling con límite y respuestas ante fallas.
- `terminal-channel`: el canal de chat por terminal sobre el núcleo, con su arranque (API key) y su loop de entrada y salida.

### Modified Capabilities
<!-- Ninguna: client-accounts, faq-search y sensitive-data-filter se usan sin cambiar sus requisitos. -->

## Fuera de alcance

- Historial persistente en SQLite: el historial es una lista en memoria por sesión (`add-conversation-history`).
- Derivación a una persona con número de gestión (`escalate_to_human`): por ahora el prompt ofrece el 0800 y pedir hablar con una persona del equipo de atención (`add-human-escalation`).
- Canal de Telegram (`add-telegram-channel`); el núcleo queda listo para que lo use.
- Autenticación real del cliente: `/login` con un teléfono es una simulación (ver `DECISIONES.md` 1.4).
- Verificar con tests automáticos lo que depende del modelo (tono, no inventar, resistencia a prompt injection): se cubre con pruebas manuales con la API real.
- Credenciales distintas de `ANTHROPIC_API_KEY` (por ejemplo `ant auth login`).
- Streaming de la respuesta.

## Impact

- Módulos nuevos: `src/nimbo/session.py`, `src/nimbo/tools.py`, `src/nimbo/prompt.py`, `src/nimbo/agent.py` y `src/nimbo/channels/terminal.py`; `src/nimbo/__init__.py` pasa a arrancar el canal de terminal.
- Dependencia nueva: `anthropic` (SDK oficial).
- Tests nuevos: `tests/test_session.py`, `tests/test_tools.py`, `tests/test_agent.py`, `tests/test_terminal.py`, con un cliente LLM falso en `tests/fakes.py`.
- Requiere `ANTHROPIC_API_KEY` en `.env` para usarlo (no para los tests).
