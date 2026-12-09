# Spec Delta

## MODIFIED Requirements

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
