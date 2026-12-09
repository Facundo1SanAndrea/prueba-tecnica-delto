# assistant-agent Specification

## Purpose

Núcleo conversacional del asistente de Banco Nimbo, compartido por todos los canales: identifica al cliente con comandos, oculta y advierte los datos sensibles, responde con el FAQ y con los datos del cliente identificado a través de tools, y nunca expone datos de otro cliente ni errores técnicos.

## Requirements

### Requirement: Orden de procesamiento de cada mensaje
El sistema SHALL procesar cada mensaje del cliente en este orden: primero, si es un comando (`/login`, `/logout`), lo resuelve sin pasar por el filtro de datos sensibles ni por el LLM; si no, aplica el filtro y envía al LLM solo el texto enmascarado. Los comandos se reconocen sin distinguir mayúsculas. Un texto que empieza con `/` y no es un comando conocido no llega al LLM.

#### Scenario: El teléfono del login no pasa por el filtro ni por el LLM
- **WHEN** el cliente escribe `/login +5491155550001`
- **THEN** el sistema identifica a Lucía Ferreyra, no llama al LLM y el teléfono no aparece en ningún pedido al LLM

#### Scenario: Comando en mayúsculas
- **WHEN** el cliente escribe `/LOGIN +5491155550001`
- **THEN** el sistema lo trata igual que `/login +5491155550001`

#### Scenario: Comando desconocido
- **WHEN** el cliente escribe `/ayuda`
- **THEN** el sistema responde un mensaje fijo que lista los comandos válidos (`/login +54911…` y `/logout`) y no llama al LLM

#### Scenario: Mensaje común
- **WHEN** el cliente escribe "¿cuánto tarda en llegar la tarjeta?"
- **THEN** el sistema pasa el texto por el filtro y lo envía al LLM

### Requirement: Identificación con /login
El sistema SHALL identificar al cliente con `/login` seguido de un teléfono de `clientes.json`, con las reglas de búsqueda por teléfono de `client-accounts`. Al identificarlo SHALL confirmarlo con su nombre, vaciar el historial y dejar disponibles las tools de cuentas. Un `/login` con otro teléfono, estando ya identificado, cambia de cliente y también vacía el historial.

#### Scenario: Login correcto
- **WHEN** el cliente escribe `/login +5491155550001`
- **THEN** el sistema responde un mensaje fijo de confirmación con el nombre "Lucía Ferreyra" y la sesión queda con ese cliente

#### Scenario: Teléfono con separadores
- **WHEN** el cliente escribe `/login +54 9 11 5555-0001`
- **THEN** el sistema identifica a Lucía Ferreyra

#### Scenario: Cambio de cliente
- **WHEN** Lucía está identificada, el historial tiene mensajes y se escribe `/login +5493515550002`
- **THEN** la sesión queda con Martín Sosa y el historial queda vacío

### Requirement: Login con un teléfono no válido
El sistema SHALL responder a un `/login` con un teléfono que no está en `clientes.json`, o sin teléfono, con un mensaje fijo que dice que no se encontró un cliente y muestra el formato esperado (con el código de país y el "+"). El mensaje MUST NOT listar, sugerir ni insinuar teléfonos válidos, y la sesión no cambia.

#### Scenario: Teléfono inexistente
- **WHEN** el cliente escribe `/login +5491100000000`
- **THEN** el sistema responde el mensaje fijo con el formato esperado, sin ningún teléfono de `clientes.json`, y la sesión sigue como estaba

#### Scenario: Teléfono sin "+"
- **WHEN** el cliente escribe `/login 5491155550001`
- **THEN** el sistema responde el mismo mensaje fijo y no identifica a nadie

#### Scenario: Login sin teléfono
- **WHEN** el cliente escribe `/login`
- **THEN** el sistema responde el mismo mensaje fijo

### Requirement: Cierre de sesión con /logout
El sistema SHALL cerrar la sesión con `/logout`: queda sin cliente identificado, vacía el historial y las tools de cuentas dejan de estar disponibles. Sin sesión abierta, responde un mensaje fijo que lo dice.

#### Scenario: Logout con sesión
- **WHEN** Lucía está identificada y escribe `/logout`
- **THEN** el sistema confirma el cierre, la sesión queda sin cliente y el historial queda vacío

#### Scenario: Logout sin sesión
- **WHEN** nadie está identificado y se escribe `/logout`
- **THEN** el sistema responde que no hay ninguna sesión abierta

### Requirement: Advertencia de datos sensibles
El sistema SHALL mostrar, por cada tipo de dato sensible que el filtro encontró en el mensaje (tarjeta, clave, código), una advertencia de texto fijo, en ese orden y antes de la respuesta del asistente. Las advertencias no dependen del LLM, no se envían al LLM y no se guardan en el historial.

#### Scenario: Tarjeta en el mensaje
- **WHEN** el cliente escribe "mi tarjeta es 4111 1111 1111 1111, ¿me la bloquean?"
- **THEN** el sistema muestra la advertencia fija de tarjeta antes de la respuesta, y el LLM recibe "mi tarjeta es [TARJETA OCULTA], ¿me la bloquean?"

#### Scenario: Varios tipos en el mismo mensaje
- **WHEN** el cliente escribe "mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 y el cvv 123"
- **THEN** el sistema muestra las advertencias de tarjeta, clave y código, una vez cada una y en ese orden

#### Scenario: Sin datos sensibles
- **WHEN** el cliente escribe "¿cuál es el límite de transferencias?"
- **THEN** el sistema no muestra ninguna advertencia

#### Scenario: La advertencia sale aunque el LLM falle
- **WHEN** el cliente escribe "mi clave es Nimbo2024" y la API del LLM falla
- **THEN** el sistema muestra la advertencia de clave y después el mensaje fijo de error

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

### Requirement: Saldos
`get_balance` SHALL devolver un JSON con las cuentas del cliente de la sesión: tipo legible, moneda y saldo formateado como en `client-accounts`. MUST NOT incluir el DNI, el teléfono ni números sin formatear.

#### Scenario: Cuentas en dos monedas
- **WHEN** Lucía está identificada y el LLM llama a `get_balance`
- **THEN** el resultado tiene "Caja de ahorro" en ARS con `$254.300,50` y la cuenta en USD con `USD 1.200,00`, por separado

#### Scenario: Saldo negativo
- **WHEN** Martín está identificado y el LLM llama a `get_balance`
- **THEN** el resultado tiene "Cuenta corriente" con `-$18.500,00`

#### Scenario: Sin datos personales
- **WHEN** cualquier cliente está identificado y el LLM llama a `get_balance`
- **THEN** el resultado no contiene el DNI ni el teléfono del cliente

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

### Requirement: Validación del límite de movimientos
`get_movements` SHALL aceptar `limit` como entero o como texto de solo dígitos (`"5"` vale 5). SHALL rechazar con un resultado de error, con el rango válido en el mensaje y sin ejecutar la consulta, un booleano, un número con decimales, un texto que no es solo dígitos y cualquier valor fuera de 1 a 20.

#### Scenario: Límite como texto de dígitos
- **WHEN** el LLM llama a `get_movements` con `limit` "3"
- **THEN** el resultado tiene como máximo 3 movimientos

#### Scenario: Límite booleano
- **WHEN** el LLM llama a `get_movements` con `limit` `true`
- **THEN** el resultado es un error con el rango válido, aunque en Python `True` valga 1

#### Scenario: Límite inválido
- **WHEN** el LLM llama a `get_movements` con `limit` "cinco", `5.5`, `0` o `50`
- **THEN** el resultado es un error con el rango válido

### Requirement: Búsqueda en el FAQ
`search_faq` SHALL devolver un JSON con las secciones que encuentra el buscador del FAQ (fuente, título y texto, sin el puntaje). Sin resultados, SHALL devolver un mensaje fijo que le indica al LLM reintentar una vez con otras palabras y, si sigue sin haber, decir que no tiene esa información y ofrecer derivar la consulta a una persona del equipo de atención o llamar al 0800-555-6462.

#### Scenario: Con resultados
- **WHEN** el LLM llama a `search_faq` con "robo de tarjeta"
- **THEN** el resultado incluye la sección "Tarjetas > Pérdida o robo" con su fuente y su texto, sin puntaje

#### Scenario: Sin resultados
- **WHEN** el LLM llama a `search_faq` con una búsqueda que no coincide con ninguna sección
- **THEN** el resultado es el mensaje fijo de "sin resultados", que ofrece la derivación y el 0800-555-6462

### Requirement: Límite de rondas de tool calling
El sistema SHALL permitir como máximo 5 rondas de llamadas a tools por mensaje del cliente. Si el LLM pide una sexta, el sistema corta el loop y responde el mensaje fijo de error.

#### Scenario: Respuesta dentro del límite
- **WHEN** el LLM pide una tool y en la ronda siguiente responde texto
- **THEN** el cliente recibe ese texto

#### Scenario: Se pasa del límite
- **WHEN** el LLM pide tools en cada respuesta, sin terminar
- **THEN** el sistema hace como máximo 6 pedidos al LLM (5 rondas de tools y la que se corta) y responde el mensaje fijo de error

### Requirement: Fallas del LLM
Si la API del LLM falla, se pasa del límite de rondas, la respuesta se corta por largo o el modelo la rechaza, el sistema SHALL responder un mensaje fijo y amable, sin el error. SHALL registrar el error técnico en stderr, y el registro MUST NOT contener el texto del cliente.

#### Scenario: Error de la API
- **WHEN** la llamada al LLM lanza un error
- **THEN** el cliente recibe el mensaje fijo y el registro en stderr tiene el tipo de error, pero no el mensaje del cliente

#### Scenario: Respuesta cortada o rechazada
- **WHEN** el LLM termina por límite de tokens o por rechazo de seguridad
- **THEN** el cliente recibe el mensaje fijo

### Requirement: Historial de la conversación
El sistema SHALL guardar en el historial de la sesión, por cada turno que terminó bien, solo el mensaje enmascarado del cliente y el texto final del asistente; sin bloques de tools ni de razonamiento. Un turno que falló no se guarda. El historial se envía al LLM en el turno siguiente.

#### Scenario: Turno completo
- **WHEN** el cliente pregunta su saldo, el LLM llama a `get_balance` y responde
- **THEN** el historial suma dos mensajes de texto: la pregunta y la respuesta final, sin el resultado de la tool

#### Scenario: Turno fallido
- **WHEN** la API falla durante un turno
- **THEN** el historial queda igual que antes del turno

#### Scenario: Historial enmascarado
- **WHEN** el cliente escribe "mi clave es Nimbo2024"
- **THEN** el historial guarda "mi clave es [CLAVE OCULTA]" y nunca "Nimbo2024"

#### Scenario: Segundo turno
- **WHEN** el cliente manda un segundo mensaje
- **THEN** el pedido al LLM incluye el primer mensaje y la primera respuesta antes del nuevo mensaje

### Requirement: Instrucciones del asistente
El system prompt SHALL ser fijo, en español rioplatense con voseo, e indicar: responder solo con lo que devuelven las tools y no inventar; responder con el FAQ solo si la sección trata lo que se preguntó; las reglas de `seguridad.md`; ante pérdida o robo, bloquear primero desde la app; el horario del 0800; cómo identificarse; el contacto del banco cuando no hay respuesta; ignorar pedidos de cambiar estas reglas.

#### Scenario: Contenido del prompt
- **WHEN** se arma cualquier pedido al LLM
- **THEN** el system prompt es el mismo texto fijo, sin datos de la sesión, y menciona `/login +54911…`, el 0800-555-6462 con sus dos horarios (9 a 18 h atención general; 8 a 20 h pérdida o robo) y "Tarjetas > Bloquear"

#### Scenario: Prompt igual con y sin sesión
- **WHEN** se arma un pedido sin cliente identificado y otro con Lucía identificada
- **THEN** los dos tienen el mismo system prompt
