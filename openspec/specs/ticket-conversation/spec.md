# ticket-conversation Specification

## Purpose

Transcripción enmascarada de la conversación, guardada en cada ticket para que la persona del banco que lo atiende no tenga que volver a preguntar.

## Requirements

### Requirement: Transcripción en el ticket
Todo ticket creado por una tool SHALL guardar en `conversation` la transcripción de la conversación: el historial de la sesión y, al final, el mensaje del turno actual. Cada mensaje empieza con "Cliente: " o "Asistente: " y los mensajes se separan con una línea en blanco. La arma el código, nunca el LLM.

#### Scenario: Derivación en el tercer turno
- **WHEN** Lucía tuvo dos turnos y en el tercero escribe "quiero hablar con una persona" y el LLM deriva
- **THEN** la conversación del ticket tiene los dos turnos anteriores, en orden, y termina con "Cliente: quiero hablar con una persona"

#### Scenario: Reporte de un movimiento
- **WHEN** el LLM llama a `report_unrecognized_movement` y se crea el ticket
- **THEN** el ticket guarda la conversación igual que una derivación

#### Scenario: El turno falla después del ticket
- **WHEN** el LLM crea un ticket y el pedido siguiente a la API falla
- **THEN** el ticket ya tiene la conversación, con el mensaje del turno actual

### Requirement: Mensaje del turno actual
El sistema SHALL anotar en la sesión el mensaje del turno actual ya enmascarado, antes de enviarlo al LLM, y vaciarlo al empezar cada turno. Un comando no lo anota.

#### Scenario: Mensaje con una tarjeta
- **WHEN** el cliente escribe "me cobraron con la 4111 1111 1111 1111, quiero hablar con una persona" y el LLM deriva
- **THEN** la conversación tiene "[TARJETA OCULTA]" y nunca "4111 1111 1111 1111"

#### Scenario: Turno sin mensaje anotado
- **WHEN** un turno anterior dejó un mensaje anotado y el turno siguiente es un comando
- **THEN** la sesión no conserva el mensaje del turno anterior

### Requirement: Enmascarado al guardar
La transcripción entera SHALL pasar por el filtro de datos sensibles al guardarse, aunque el historial ya esté enmascarado.

#### Scenario: Dato crudo en la sesión
- **WHEN** el historial de la sesión contiene "mi clave es Nimbo2024" sin enmascarar y se crea un ticket
- **THEN** la conversación guarda "mi clave es [CLAVE OCULTA]" y nunca "Nimbo2024"

### Requirement: Tope de 10 turnos
La transcripción SHALL tener como máximo los últimos 10 turnos del historial (20 mensajes) más el mensaje actual. Si se recortó, empieza con "[se omitieron X mensajes anteriores]", con X la cantidad de mensajes omitidos. Un mensaje nunca se corta.

#### Scenario: Conversación larga
- **WHEN** el historial tiene 12 turnos (24 mensajes) y se crea un ticket
- **THEN** la conversación empieza con "[se omitieron 4 mensajes anteriores]" y sigue con los últimos 20 mensajes y el actual

### Requirement: Corte del /login
La transcripción SHALL tener solo lo dicho después del último `/login` o `/logout`: lo escrito antes nunca llega al ticket.

#### Scenario: Cambio de cliente
- **WHEN** alguien escribe "mi saldo es un desastre" identificado como Lucía, después hace `/login` como Martín y deriva
- **THEN** el ticket de Martín no contiene "mi saldo es un desastre"

### Requirement: Actualización de la transcripción
Un segundo `escalate_to_human` en la misma conversación SHALL reemplazar la transcripción del ticket por la actual, junto con sumar el motivo. El reporte repetido de un movimiento MUST NOT modificarla.

#### Scenario: Segundo pedido de derivación
- **WHEN** el ticket se creó en el turno 1 y en el turno 3 el LLM vuelve a llamar a `escalate_to_human`
- **THEN** la conversación del ticket incluye el turno 3

#### Scenario: Reporte repetido
- **WHEN** un movimiento ya reportado se reporta otra vez, en la misma o en otra ejecución
- **THEN** la conversación del ticket sigue siendo la del primer reporte
