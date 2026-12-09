# unrecognized-movement Specification

## Purpose

Reclamo prioritario por un movimiento que el cliente no reconoce: el código identifica el movimiento entre los del cliente de la sesión y le pasa al banco sus datos verificados en un ticket.

## Requirements

### Requirement: Identificador de movimiento
Cada movimiento SHALL tener un identificador `mov-` seguido de 6 caracteres hexadecimales del `hashlib.sha256` del id del cliente y la posición del movimiento en el archivo. MUST salir igual en cada llamada y en cada ejecución, con cualquier filtro o límite, y no contener datos del movimiento ni del cliente.

#### Scenario: Valor conocido
- **WHEN** se cargan los clientes de `clientes.json`
- **THEN** el primer movimiento de Lucía tiene el identificador fijado por un test, calculado con `hashlib.sha256` (no con `hash()`, que cambia entre ejecuciones)

#### Scenario: Igual con cualquier filtro
- **WHEN** Lucía está identificada y el LLM llama a `get_movements` sin parámetros y después con `currency` "USD"
- **THEN** la "Compra en el exterior" tiene el mismo identificador en los dos resultados

#### Scenario: Distinto entre clientes
- **WHEN** se cargan los clientes de `clientes.json`
- **THEN** ningún identificador se repite, tampoco entre el primer movimiento de Lucía y el de Martín

### Requirement: Reporte de un movimiento no reconocido
Con un cliente identificado, `report_unrecognized_movement(movement_id, reason)` SHALL buscar el movimiento solo entre los del cliente de la sesión y crear un ticket con categoría `movimiento_no_reconocido` y prioridad `alta`, fijadas por el sistema, y devolver su número, los datos del movimiento y una nota fija: el número ya lleva el caso a una persona y no hay que usar `escalate_to_human` por ese movimiento. `reason` es opcional; sin él se guarda un motivo fijo.

#### Scenario: Reporte de Lucía
- **WHEN** Lucía está identificada y el LLM llama a `report_unrecognized_movement` con el identificador de "Compra en el exterior"
- **THEN** se guarda un ticket con el cliente `c-001`, categoría `movimiento_no_reconocido` y prioridad `alta`, y el LLM recibe el número, los datos del movimiento y la nota de no derivar aparte

#### Scenario: Sin motivo
- **WHEN** el LLM llama a `report_unrecognized_movement` solo con el identificador
- **THEN** el ticket guarda el motivo fijo del sistema

#### Scenario: Movimiento positivo
- **WHEN** Martín está identificado y reporta el movimiento "Sueldo"
- **THEN** se crea el ticket igual que con un débito

### Requirement: Los datos del movimiento salen del código
El detalle del ticket SHALL ser un JSON armado desde los datos del banco: identificador, fecha ISO, descripción, monto sin formatear y moneda. Cualquier dato del movimiento, cliente o prioridad que mande el LLM MUST ignorarse. El motivo pasa por el filtro de datos sensibles.

#### Scenario: Datos inventados por el LLM
- **WHEN** el LLM llama con el identificador de "Supermercado La Esquina" y además `amount` "-1.00", `description` "Otra cosa", `client_id` "c-002" y `priority` "normal"
- **THEN** el ticket es de `c-001`, con prioridad `alta` y detalle `{"movement_id": ..., "date": "2026-11-28", "description": "Supermercado La Esquina", "amount": "-45200.00", "currency": "ARS"}`

### Requirement: Identificador desconocido
Un identificador que no está entre los movimientos del cliente de la sesión SHALL dar un resultado de error, sin crear ticket. Vale igual para uno inventado y para uno de otro cliente.

#### Scenario: Identificador de otro cliente
- **WHEN** Lucía está identificada y el LLM usa el identificador del "Sueldo" de Martín
- **THEN** el LLM recibe un error y no se guarda ningún ticket

#### Scenario: Identificador inventado
- **WHEN** el LLM usa `mov-000000` o un valor que no es texto
- **THEN** el LLM recibe un error y no se guarda ningún ticket

### Requirement: Un ticket por movimiento
Si en la base ya hay un ticket con el mismo cliente, la categoría `movimiento_no_reconocido` y el mismo identificador, el sistema SHALL devolver ese número con `already_created`, sin crear otro ni mostrar otra confirmación. Movimientos distintos dan tickets distintos, independientes del ticket de `escalate_to_human`.

#### Scenario: Mismo movimiento dos veces
- **WHEN** ya se reportó la "Compra en el exterior" de Lucía, también en una ejecución anterior, y el LLM la vuelve a reportar
- **THEN** recibe el mismo número con `already_created`, no se guarda otro ticket y la respuesta no trae otra confirmación

#### Scenario: Dos movimientos
- **WHEN** Lucía reporta dos movimientos distintos
- **THEN** se guardan dos tickets y se muestran dos confirmaciones

#### Scenario: Con una derivación previa
- **WHEN** en la conversación ya hay un ticket de `escalate_to_human` y el LLM reporta un movimiento
- **THEN** se crea un ticket nuevo para el movimiento

### Requirement: Categoría exclusiva
`escalate_to_human` MUST NOT aceptar la categoría `movimiento_no_reconocido`: los tickets de prioridad alta por un movimiento solo salen de `report_unrecognized_movement`.

#### Scenario: Categoría del reporte en la derivación
- **WHEN** el LLM llama a `escalate_to_human` con `category` "movimiento_no_reconocido"
- **THEN** recibe el error de categoría y no se guarda ningún ticket

### Requirement: Instrucciones del reporte
El system prompt SHALL indicar: no mostrar el identificador; si fue con tarjeta, bloquearla desde la app y llamar al 0800, sin decir nunca que se bloqueó; no derivar además por el mismo movimiento; y si no aparece, derivar con `escalate_to_human` como reclamo.

#### Scenario: Reglas del reporte en el prompt
- **WHEN** se arma cualquier pedido al LLM
- **THEN** el system prompt incluye las cuatro reglas
