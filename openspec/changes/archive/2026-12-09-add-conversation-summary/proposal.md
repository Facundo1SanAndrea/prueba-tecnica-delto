# Proposal

## Why

Hoy el ticket llega al banco con el motivo y, en un reporte, los datos del movimiento, pero sin lo que se habló: la persona que lo atiende tiene que volver a preguntar. Es la tercera feature del cambio de alcance (`DECISIONES.md` 1.11) y la segunda parte de la idea propia: **el caso llega al banco completo**. La columna `conversation` del ticket ya existe y está vacía.

## What Changes

- Cada ticket creado con `open_ticket` guarda la transcripción de la conversación: los últimos 10 turnos del historial más el mensaje del turno actual, con "Cliente:" y "Asistente:", mensajes separados por una línea en blanco, y la marca "[se omitieron X mensajes anteriores]" si se recortó.
- La sesión guarda el mensaje del turno actual ya enmascarado (`Session.current_message`), que se vacía al empezar cada turno: cuando la tool crea el ticket, ese mensaje todavía no está en el historial.
- La transcripción entera pasa por el filtro de datos sensibles al guardarse, aunque el historial ya esté enmascarado.
- Un segundo `escalate_to_human` (que suma su motivo con `add_reason`) reemplaza la transcripción por la nueva; el reporte repetido de un movimiento no la toca.

## Capabilities

### New Capabilities
- `ticket-conversation`: transcripción enmascarada de la conversación, guardada en el ticket para la persona que lo atiende.

### Modified Capabilities
- `human-escalation`: el ticket ya no deja la conversación vacía.

## Fuera de alcance

- Un resumen escrito por el LLM ("con más tiempo": como campo aparte, que nunca reemplace la transcripción).
- Los turnos anteriores a un `/login`: el historial se vacía al loguear y no se recuperan (límite documentado).
- Un tope por mensaje: un mensaje muy largo entra entero (límite documentado).
- Historial en SQLite y una vista para el humano.

## Impact

- Código: `session.py` (`current_message` y la función que arma la transcripción), `agent.py` (asigna y vacía `current_message`), `tickets.py` (`conversation` en `create_ticket` y `add_reason`, con `mask_sensitive`), `tools.py` (`open_ticket` y `_escalate` pasan la transcripción).
- Base: sin cambios de esquema (`conversation` ya existe).
- Dependencias: ninguna nueva.
