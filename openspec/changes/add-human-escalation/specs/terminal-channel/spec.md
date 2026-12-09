# Spec Delta

## MODIFIED Requirements

### Requirement: Loop de chat
El canal SHALL leer cada línea que escribe el cliente, pasarla al núcleo y mostrar la respuesta: primero las advertencias, después el texto del asistente y al final las confirmaciones de los tickets creados, si hubo. Una línea vacía o de solo espacios se ignora, sin llamar al núcleo. Todo el comportamiento (comandos, filtro, agente) es el del núcleo: el canal no lo repite.

#### Scenario: Mensaje con advertencia
- **WHEN** el cliente escribe un mensaje con un número de tarjeta
- **THEN** la terminal muestra la advertencia de tarjeta y después la respuesta del asistente

#### Scenario: Línea vacía
- **WHEN** el cliente aprieta Enter sin escribir nada
- **THEN** no se llama al núcleo y se vuelve a esperar un mensaje

#### Scenario: Mensaje que crea un ticket
- **WHEN** el núcleo responde con un texto y confirmaciones de tickets
- **THEN** la terminal muestra primero el texto del asistente y después cada confirmación con su número de gestión
