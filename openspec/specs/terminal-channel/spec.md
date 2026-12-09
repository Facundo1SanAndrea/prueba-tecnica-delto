# terminal-channel Specification

## Purpose

Canal de chat por terminal del asistente de Banco Nimbo: permite conversar y probar el núcleo sin Telegram, con el mismo comportamiento que cualquier otro canal.

## Requirements

### Requirement: Arranque con API key
Al arrancar, el canal SHALL verificar que `ANTHROPIC_API_KEY` tenga un valor (del entorno o del `.env`). Si falta o está vacía, SHALL mostrar en stderr un mensaje que dice qué hacer (copiar `.env.example` a `.env` y completar la key) y terminar con código de salida 1, sin abrir el chat.

#### Scenario: Sin API key
- **WHEN** se arranca el asistente sin `ANTHROPIC_API_KEY`
- **THEN** sale el mensaje con la instrucción en stderr y el programa termina con código 1

#### Scenario: Con API key
- **WHEN** se arranca el asistente con `ANTHROPIC_API_KEY` completa
- **THEN** se muestra un mensaje de bienvenida que explica cómo identificarse con `/login +54911…` y se espera el primer mensaje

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

### Requirement: Salida del chat
El canal SHALL terminar de forma ordenada, con un mensaje de despedida y sin mostrar una traza de error, cuando la entrada se cierra (Ctrl+D, o Ctrl+Z y Enter en Windows) o el cliente interrumpe con Ctrl+C.

#### Scenario: Ctrl+C
- **WHEN** el cliente aprieta Ctrl+C mientras espera un mensaje
- **THEN** la terminal muestra la despedida y el programa termina sin traza de error

#### Scenario: Fin de la entrada
- **WHEN** la entrada se cierra
- **THEN** la terminal muestra la despedida y el programa termina sin traza de error
