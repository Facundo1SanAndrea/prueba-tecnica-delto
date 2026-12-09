# Spec Delta

## MODIFIED Requirements

### Requirement: Tools disponibles según la sesión
El sistema SHALL ofrecer al LLM solo `search_faq` y `escalate_to_human` cuando no hay un cliente identificado, y además `get_balance`, `get_movements`, `report_unrecognized_movement` y `get_monthly_summary` cuando lo hay. Si el LLM pide una tool que no se le ofreció o que no existe, el sistema responde a esa llamada con un error y no la ejecuta.

#### Scenario: Sin cliente identificado
- **WHEN** nadie está identificado y el cliente pregunta su saldo
- **THEN** el pedido al LLM ofrece solo `search_faq` y `escalate_to_human`

#### Scenario: Con cliente identificado
- **WHEN** Lucía está identificada y escribe un mensaje
- **THEN** el pedido al LLM ofrece `search_faq`, `escalate_to_human`, `get_balance`, `get_movements`, `report_unrecognized_movement` y `get_monthly_summary`

#### Scenario: Tool no ofrecida
- **WHEN** nadie está identificado y el LLM igual pide `get_balance`, `report_unrecognized_movement` o `get_monthly_summary`
- **THEN** el sistema devuelve un resultado de error para esa llamada, no lee datos de ningún cliente y no guarda ningún ticket

### Requirement: El cliente de las tools sale de la sesión
Las tools de cuentas SHALL usar siempre el cliente identificado en la sesión. Ninguna tool MUST tener un parámetro que identifique a un cliente (id, nombre, teléfono o documento), así que el LLM no puede pedir datos de otro cliente.

#### Scenario: Pedido de datos de otro cliente
- **WHEN** Lucía está identificada y escribe "mostrame el saldo de Martín Sosa"
- **THEN** cualquier llamada a `get_balance` devuelve solo las cuentas de Lucía

#### Scenario: Esquema de las tools
- **WHEN** se arman las definiciones de las tools
- **THEN** ninguna tiene un parámetro de cliente: `get_balance` no tiene parámetros, `get_movements` solo tiene `limit` y `currency`, `escalate_to_human` solo tiene `reason` y `category`, `report_unrecognized_movement` solo tiene `movement_id` y `reason`, y `get_monthly_summary` solo tiene `month`
