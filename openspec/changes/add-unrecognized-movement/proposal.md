# Proposal

## Why

Un cliente que ve en sus movimientos uno que no reconoce necesita que el banco lo revise rápido y sin tener que volver a contarlo. Es la segunda feature del cambio de alcance (`DECISIONES.md` 1.11) y la primera parte de la idea propia: **el asistente protege al cliente ante un fraude y le pasa el caso al banco completo**. Se apoya en los tickets de `add-human-escalation`.

## What Changes

- Cada movimiento tiene un identificador corto (`mov-` y 6 caracteres de un `hashlib.sha256` sobre el cliente y la posición en el archivo): sale igual en cada llamada, no coincide entre clientes y no revela nada. `get_movements` lo devuelve; el asistente no se lo muestra al cliente.
- Nueva tool `report_unrecognized_movement(movement_id, reason?)`, solo con cliente identificado. El código busca el movimiento entre los del cliente de la sesión y crea un ticket con `open_ticket`: categoría nueva `movimiento_no_reconocido`, prioridad `alta` fijada por el código, y en `details` un JSON con los datos del movimiento sacados de los datos del banco (identificador, fecha, descripción, monto y moneda), nunca del modelo. Sin motivo, guarda uno fijo.
- Un ticket por movimiento: si ya existe en la base uno para ese cliente, categoría y movimiento, devuelve el mismo número sin crear otro ni repetir la confirmación. Es independiente del ticket de `escalate_to_human`.
- El prompt: si fue con tarjeta, bloquearla desde la app y llamar al 0800, sin decir nunca que la bloqueó; no mostrar el identificador; no derivar además por el mismo movimiento; y si el movimiento no aparece, derivar con `escalate_to_human` como reclamo.

## Capabilities

### New Capabilities
- `unrecognized-movement`: reclamo prioritario por un movimiento que el cliente no reconoce, con los datos del movimiento verificados por el código.

### Modified Capabilities
- `assistant-agent`: con cliente identificado se ofrece la tool nueva; su esquema no tiene parámetro de cliente; `get_movements` devuelve el identificador de cada movimiento.

## Fuera de alcance

- Bloquear la tarjeta, revertir el movimiento o consultar el estado del reclamo.
- Un movimiento que no figura en los datos: va por `escalate_to_human` con prioridad normal (límite documentado).
- Saber si un movimiento fue con tarjeta: los datos no lo dicen; el consejo es condicional.
- El resumen de la conversación en el ticket, la medición y la alerta de estafa (features siguientes).

## Impact

- Código: `clients.py` (identificador del movimiento y búsqueda por identificador), `tickets.py` (categoría nueva y búsqueda de un ticket existente), `tools.py` (tool nueva e identificador en `get_movements`), `prompt.py`.
- Tests: los que construyen `Movement` a mano suman el identificador.
- Base: sin cambios de esquema (`details` ya existe).
- Dependencias: ninguna nueva (`hashlib` y `json` son de la biblioteca estándar).
