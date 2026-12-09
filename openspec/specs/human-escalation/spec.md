# human-escalation Specification

## Purpose

Deriva la consulta de un cliente a una persona del equipo de atención de Banco Nimbo con un ticket simulado y un número de gestión para seguirla, como dice `atencion.md`.

## Requirements

### Requirement: Derivación con número de gestión
El sistema SHALL ofrecer al LLM la tool `escalate_to_human`, con un motivo (`reason`) y una categoría (`category`: `reclamo`, `sin_informacion` o `pedido_de_persona`). Al llamarla, el sistema SHALL guardar un ticket y devolverle al LLM el número de gestión.

#### Scenario: Derivación de un reclamo
- **WHEN** Lucía está identificada y el LLM llama a `escalate_to_human` con categoría `reclamo` y un motivo
- **THEN** queda guardado un ticket con esa categoría y el LLM recibe su número de gestión

### Requirement: Derivación con y sin cliente identificado
`escalate_to_human` SHALL ofrecerse siempre, haya o no un cliente identificado. Sin cliente, el ticket SHALL guardarse sin cliente.

#### Scenario: Sin cliente identificado
- **WHEN** nadie está identificado y el LLM llama a `escalate_to_human`
- **THEN** se guarda un ticket sin cliente y el LLM recibe su número de gestión

### Requirement: El cliente del ticket sale de la sesión
El cliente del ticket SHALL ser siempre el identificado en la sesión. La tool MUST NOT tener un parámetro que identifique a un cliente; si el LLM manda uno igual, se ignora.

#### Scenario: El LLM manda otro cliente
- **WHEN** Lucía está identificada y el LLM llama a `escalate_to_human` con un `client_id` de Martín en el input
- **THEN** el ticket queda con el cliente de Lucía

#### Scenario: Esquema de la tool
- **WHEN** se arma la definición de `escalate_to_human`
- **THEN** solo tiene los parámetros `reason` y `category`

### Requirement: Formato del número de gestión
El número de gestión SHALL tener la forma `NIM-` seguida de 6 caracteres que alternan letra mayúscula y dígito, sin caracteres confusos (0, 1, I, L, O). Así nunca tiene dos dígitos seguidos, y el filtro de datos sensibles MUST dejarlo intacto aunque el cliente lo escriba junto a la palabra "código".

#### Scenario: Forma del número
- **WHEN** se generan muchos números de gestión
- **THEN** todos tienen la forma `NIM-` y letra, dígito, letra, dígito, letra, dígito, sin 0, 1, I, L ni O

#### Scenario: El filtro no lo enmascara
- **WHEN** el cliente escribe "mi código de gestión es NIM-K7Q4M2"
- **THEN** el filtro devuelve el mismo texto y no encuentra datos sensibles

### Requirement: Números de gestión únicos
Dos tickets MUST NOT tener el mismo número. Si el número generado ya existe, el sistema SHALL generar otro.

#### Scenario: Colisión
- **WHEN** el primer número generado ya pertenece a otro ticket
- **THEN** el ticket nuevo se guarda con el siguiente número generado

### Requirement: Datos del ticket
El ticket SHALL guardar la fecha y hora, el cliente de la sesión (o ninguno), la categoría, la prioridad, el motivo pasado por el filtro de datos sensibles y la transcripción de la conversación (ver `ticket-conversation`). La prioridad de `escalate_to_human` SHALL ser `normal`, fijada por el sistema. El ticket MUST NOT guardar el DNI, el teléfono ni el nombre del cliente. En una derivación, el detalle queda vacío.

#### Scenario: Motivo con un dato sensible
- **WHEN** el LLM llama a `escalate_to_human` con un motivo que contiene "mi clave es Nimbo2024"
- **THEN** el ticket guarda "mi clave es [CLAVE OCULTA]" y nunca "Nimbo2024"

#### Scenario: Prioridad fijada por el sistema
- **WHEN** el LLM llama a `escalate_to_human` con un parámetro `priority` "alta"
- **THEN** el ticket queda con prioridad `normal`

#### Scenario: Sin datos personales
- **WHEN** Lucía está identificada y se guarda un ticket de derivación
- **THEN** el sistema no guarda su DNI, su teléfono ni su nombre (el `/login` con el teléfono es un comando y no entra a la transcripción), y el detalle queda vacío

### Requirement: Validación de la derivación
Si la categoría no es una de las válidas o el motivo no es un texto con contenido, el sistema SHALL responder a la llamada con un error y MUST NOT guardar un ticket.

#### Scenario: Categoría inválida
- **WHEN** el LLM llama a `escalate_to_human` con la categoría "urgente"
- **THEN** el LLM recibe un error con las categorías válidas y no se guarda ningún ticket

#### Scenario: Motivo vacío
- **WHEN** el LLM llama a `escalate_to_human` sin motivo o con un motivo de solo espacios
- **THEN** el LLM recibe un error y no se guarda ningún ticket

### Requirement: Un ticket por conversación
Dentro de una misma conversación, un segundo llamado a `escalate_to_human` SHALL devolver el número del ticket ya creado, sin crear otro, y SHALL sumar su motivo, pasado por el filtro de datos sensibles, al motivo del ticket, separado del anterior. El resultado indica que se sumó el motivo y no hay confirmación nueva. `/login` y `/logout` SHALL olvidar el ticket de la conversación.

#### Scenario: Segundo pedido
- **WHEN** en la conversación ya se creó el ticket `NIM-K7Q4M2` y el LLM vuelve a llamar a `escalate_to_human`
- **THEN** el LLM recibe `NIM-K7Q4M2` con `already_created` y `reason_added`, y no se guarda otro ticket

#### Scenario: El motivo nuevo no se pierde
- **WHEN** el ticket `NIM-K7Q4M2` tiene el motivo "Quiere hablar con una persona" y el LLM vuelve a llamar con "No reconoce un cobro de Netflix"
- **THEN** el motivo del ticket tiene los dos, separados, en ese orden

#### Scenario: Motivo agregado con un dato sensible
- **WHEN** el segundo motivo contiene "mi clave es Nimbo2024"
- **THEN** el ticket guarda "mi clave es [CLAVE OCULTA]" y nunca "Nimbo2024"

#### Scenario: Después de /logout
- **WHEN** se creó un ticket, el cliente escribe `/logout` y después el LLM llama a `escalate_to_human`
- **THEN** se guarda un ticket nuevo con otro número

### Requirement: Confirmación al cliente
Por cada ticket creado en un turno, por cualquier tool, el sistema SHALL mostrarle al cliente una confirmación de texto fijo con su número de gestión, después de la respuesta del asistente y en el orden de creación, también si el turno falla. Las confirmaciones no dependen del LLM, no se envían al LLM y no se guardan en el historial.

#### Scenario: Confirmación del número
- **WHEN** en un turno el LLM crea el ticket `NIM-K7Q4M2` y responde con texto
- **THEN** la respuesta al cliente trae el texto del asistente y la confirmación fija con `NIM-K7Q4M2`, y el historial guarda solo el texto del asistente

#### Scenario: Ticket creado y después falla el LLM
- **WHEN** en un turno el LLM crea el ticket `NIM-K7Q4M2` y el pedido siguiente a la API falla
- **THEN** el cliente ve el mensaje fijo de error y la confirmación con `NIM-K7Q4M2`, porque el ticket ya existe

#### Scenario: Dos tickets en el mismo turno
- **WHEN** en un turno se crean dos tickets distintos, `NIM-K7Q4M2` y `NIM-B3C4D5`
- **THEN** la respuesta trae dos confirmaciones, primero la de `NIM-K7Q4M2` y después la de `NIM-B3C4D5`

#### Scenario: Segundo pedido sin confirmación nueva
- **WHEN** en un turno el LLM vuelve a llamar a `escalate_to_human` y recibe el número ya creado
- **THEN** la respuesta no trae otra confirmación

### Requirement: Ubicación de los tickets
Los tickets SHALL guardarse en una base SQLite en la ruta de `NIMBO_DB_PATH`, con `nimbo.db` en la raíz del repo por defecto. Una ruta relativa se resuelve contra la raíz del repo. Si la base no existe, se crea al arrancar.

#### Scenario: Base nueva
- **WHEN** el asistente arranca y la base no existe
- **THEN** se crea con la tabla de tickets vacía

### Requirement: Instrucciones de derivación
El system prompt SHALL indicar: derivar con `escalate_to_human` solo si el cliente lo pidió o aceptó el ofrecimiento (reclamo, pedido de una persona o consulta sin respuesta); no derivar por pérdida o robo de tarjeta; no inventar números de gestión; y, cuando no hay información, ofrecer la derivación o el 0800-555-6462.

#### Scenario: Reglas de derivación en el prompt
- **WHEN** se arma cualquier pedido al LLM
- **THEN** el system prompt incluye las reglas de consentimiento, de pérdida o robo y de no inventar números de gestión, y ofrece la derivación y el 0800 cuando no hay información
