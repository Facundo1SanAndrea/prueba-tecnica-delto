# Spec Delta

## MODIFIED Requirements

### Requirement: Tools disponibles según la sesión
El sistema SHALL ofrecer al LLM solo `search_faq` y `escalate_to_human` cuando no hay un cliente identificado, y además `get_balance` y `get_movements` cuando lo hay. Si el LLM pide una tool que no se le ofreció o que no existe, el sistema responde a esa llamada con un error y no la ejecuta.

#### Scenario: Sin cliente identificado
- **WHEN** nadie está identificado y el cliente pregunta su saldo
- **THEN** el pedido al LLM ofrece solo `search_faq` y `escalate_to_human`

#### Scenario: Con cliente identificado
- **WHEN** Lucía está identificada y escribe un mensaje
- **THEN** el pedido al LLM ofrece `search_faq`, `escalate_to_human`, `get_balance` y `get_movements`

#### Scenario: Tool no ofrecida
- **WHEN** nadie está identificado y el LLM igual pide `get_balance`
- **THEN** el sistema devuelve un resultado de error para esa llamada y no lee datos de ningún cliente

### Requirement: El cliente de las tools sale de la sesión
Las tools de cuentas SHALL usar siempre el cliente identificado en la sesión. Ninguna tool MUST tener un parámetro que identifique a un cliente (id, nombre, teléfono o documento), así que el LLM no puede pedir datos de otro cliente.

#### Scenario: Pedido de datos de otro cliente
- **WHEN** Lucía está identificada y escribe "mostrame el saldo de Martín Sosa"
- **THEN** cualquier llamada a `get_balance` devuelve solo las cuentas de Lucía

#### Scenario: Esquema de las tools
- **WHEN** se arman las definiciones de las tools
- **THEN** ninguna tiene un parámetro de cliente: `get_balance` no tiene parámetros, `get_movements` solo tiene `limit` y `currency`, y `escalate_to_human` solo tiene `reason` y `category`

### Requirement: Búsqueda en el FAQ
`search_faq` SHALL devolver un JSON con las secciones que encuentra el buscador del FAQ (fuente, título y texto, sin el puntaje). Sin resultados, SHALL devolver un mensaje fijo que le indica al LLM reintentar una vez con otras palabras y, si sigue sin haber, decir que no tiene esa información y ofrecer derivar la consulta a una persona del equipo de atención o llamar al 0800-555-6462.

#### Scenario: Con resultados
- **WHEN** el LLM llama a `search_faq` con "robo de tarjeta"
- **THEN** el resultado incluye la sección "Tarjetas > Pérdida o robo" con su fuente y su texto, sin puntaje

#### Scenario: Sin resultados
- **WHEN** el LLM llama a `search_faq` con una búsqueda que no coincide con ninguna sección
- **THEN** el resultado es el mensaje fijo de "sin resultados", que ofrece la derivación y el 0800-555-6462
