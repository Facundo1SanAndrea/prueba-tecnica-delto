# Spec Delta

## MODIFIED Requirements

### Requirement: Tools disponibles según la sesión
El sistema SHALL ofrecer al LLM solo `search_faq` y `escalate_to_human` cuando no hay un cliente identificado, y además `get_balance`, `get_movements` y `report_unrecognized_movement` cuando lo hay. Si el LLM pide una tool que no se le ofreció o que no existe, el sistema responde a esa llamada con un error y no la ejecuta.

#### Scenario: Sin cliente identificado
- **WHEN** nadie está identificado y el cliente pregunta su saldo
- **THEN** el pedido al LLM ofrece solo `search_faq` y `escalate_to_human`

#### Scenario: Con cliente identificado
- **WHEN** Lucía está identificada y escribe un mensaje
- **THEN** el pedido al LLM ofrece `search_faq`, `escalate_to_human`, `get_balance`, `get_movements` y `report_unrecognized_movement`

#### Scenario: Tool no ofrecida
- **WHEN** nadie está identificado y el LLM igual pide `get_balance` o `report_unrecognized_movement`
- **THEN** el sistema devuelve un resultado de error para esa llamada, no lee datos de ningún cliente y no guarda ningún ticket

### Requirement: El cliente de las tools sale de la sesión
Las tools de cuentas SHALL usar siempre el cliente identificado en la sesión. Ninguna tool MUST tener un parámetro que identifique a un cliente (id, nombre, teléfono o documento), así que el LLM no puede pedir datos de otro cliente.

#### Scenario: Pedido de datos de otro cliente
- **WHEN** Lucía está identificada y escribe "mostrame el saldo de Martín Sosa"
- **THEN** cualquier llamada a `get_balance` devuelve solo las cuentas de Lucía

#### Scenario: Esquema de las tools
- **WHEN** se arman las definiciones de las tools
- **THEN** ninguna tiene un parámetro de cliente: `get_balance` no tiene parámetros, `get_movements` solo tiene `limit` y `currency`, `escalate_to_human` solo tiene `reason` y `category`, y `report_unrecognized_movement` solo tiene `movement_id` y `reason`

### Requirement: Movimientos
`get_movements` SHALL devolver un JSON con los movimientos del cliente de la sesión según las reglas de `client-accounts` (5 por defecto, de 1 a 20, filtro de moneda opcional): identificador, fecha `dd/mm/aaaa`, descripción y monto formateado. Sin movimientos, una lista vacía con una nota. MUST NOT incluir el DNI, el teléfono ni números sin formatear.

#### Scenario: Movimientos con fecha y monto formateados
- **WHEN** Lucía está identificada y el LLM llama a `get_movements` sin parámetros
- **THEN** el primer movimiento tiene su identificador `mov-…`, fecha `28/11/2026`, descripción "Supermercado La Esquina" y monto `-$45.200,00`

#### Scenario: Filtro de moneda
- **WHEN** Lucía está identificada y el LLM llama a `get_movements` con `currency` "usd"
- **THEN** el resultado tiene solo la "Compra en el exterior" con `-USD 35,90`

#### Scenario: Cliente sin movimientos
- **WHEN** Ana Paz está identificada y el LLM llama a `get_movements`
- **THEN** el resultado tiene una lista de movimientos vacía y una nota que dice que no hay movimientos para mostrar
