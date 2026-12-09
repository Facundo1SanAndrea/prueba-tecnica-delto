# Proposal

## Why

`atencion.md` dice que los reclamos se derivan a una persona del equipo de atención, que da un número de gestión para seguirlos. Hoy el asistente solo ofrece el 0800 y "pedir hablar con una persona": no deriva ni da el número. Además, la derivación es la base de las features que siguen en el cambio de alcance (`DECISIONES.md` 1.11): "no reconozco este movimiento", el resumen para el humano, la medición y la alerta de estafa terminan en un ticket.

## What Changes

- Nueva tool `escalate_to_human(reason, category)`, ofrecida siempre (con o sin cliente identificado), que crea un ticket simulado con un número de gestión.
- Tickets en un SQLite chico (`nimbo.db` en la raíz, configurable con `NIMBO_DB_PATH`). El ticket guarda el cliente de la sesión (o ninguno), la categoría, la prioridad fijada por el código, el motivo enmascarado y dos campos vacíos para las features siguientes (detalle y conversación).
- Número de gestión con forma `NIM-` y letra y dígito alternados (por ejemplo `NIM-K7Q4M2`): nunca tiene dos dígitos seguidos, así que el filtro de datos sensibles no lo enmascara (cierra el pendiente (g)).
- Un ticket por conversación: un segundo pedido devuelve el mismo número; `/login` y `/logout` lo olvidan.
- El cliente ve una confirmación de texto fijo con el número, después de la respuesta del asistente.
- El prompt deriva solo con el consentimiento del cliente (reclamo, pedido de una persona o falta de información), nunca por pérdida o robo, y nunca inventa números de gestión. El mensaje de "sin resultados" del FAQ y la regla del prompt ofrecen la derivación y mantienen el 0800 como alternativa.

## Capabilities

### New Capabilities
- `human-escalation`: derivación simulada a una persona del equipo de atención, con ticket y número de gestión.

### Modified Capabilities
- `assistant-agent`: la tool nueva se ofrece siempre y no tiene parámetro de cliente; "sin resultados" del FAQ y las instrucciones del prompt ofrecen la derivación.
- `terminal-channel`: el loop de chat muestra la confirmación del ticket después de la respuesta.

## Fuera de alcance

- Consultar el estado de un ticket, cerrarlo o notificar al cliente.
- Contactar a un cliente no identificado: el banco no tiene cómo (límite documentado).
- Llenar el detalle y la conversación del ticket (features "no reconozco este movimiento" y resumen para el humano), la medición y la alerta de estafa.
- Historial de la conversación en SQLite y Telegram (pasaron a "con más tiempo").

## Impact

- Código: nuevo `src/nimbo/tickets.py`; cambios en `tools.py`, `session.py`, `agent.py`, `prompt.py`, `config.py` y `channels/terminal.py`.
- Datos: archivo `nimbo.db` (ya ignorado por `*.db` en `.gitignore`); `.env.example` suma `NIMBO_DB_PATH`.
- Dependencias: ninguna nueva (`sqlite3` y `secrets` son de la biblioteca estándar).
