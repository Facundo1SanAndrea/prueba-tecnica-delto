# Spec Delta

## MODIFIED Requirements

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
