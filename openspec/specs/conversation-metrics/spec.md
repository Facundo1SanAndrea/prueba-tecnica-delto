# conversation-metrics Specification

## Purpose

Medición de las conversaciones sin guardar texto: por qué escriben los clientes, si el asistente los pudo ayudar, y un reporte con totales para el banco.

## Requirements

### Requirement: Registro de cada turno
Cada mensaje que llega al LLM SHALL dejar un registro con el día, el id de la conversación, si había cliente identificado y el resultado del turno, más un evento por cada tool usada (con una etiqueta fija de su resultado), por la primera sección del FAQ devuelta, por la categoría de cada ticket y por cada tipo de dato sensible detectado. También se registra si el turno falla.

#### Scenario: Consulta de saldo
- **WHEN** Lucía, identificada, pregunta su saldo y el LLM usa `get_balance`
- **THEN** queda un turno identificado con resultado `con_datos` y un evento de `get_balance` con etiqueta `ok`

#### Scenario: Mensaje con una tarjeta
- **WHEN** el cliente escribe un número de tarjeta en su mensaje
- **THEN** el turno tiene un evento de dato sensible de tipo tarjeta, sin el número

### Requirement: Nunca se guarda texto
El registro SHALL guardar solo valores de conjuntos cerrados definidos por el código, o títulos de secciones del FAQ. Nunca el mensaje, la respuesta, la búsqueda ni el motivo que escribe el LLM, el argumento de un comando ni un dato sin enmascarar. Un nombre de tool que no existe se guarda como `desconocida`.

#### Scenario: Marca en todos los lugares
- **WHEN** una marca única aparece en el mensaje, la búsqueda del FAQ, el motivo de un ticket, el nombre de una tool inventada y el teléfono de un `/login` fallido
- **THEN** ninguna columna de las tablas de métricas contiene la marca

### Requirement: Resultado del turno
El código SHALL clasificar cada turno con el primero que aplique: `error` (el cliente recibió el mensaje de error), `derivado` (se creó o se reutilizó un ticket), `con_datos` (saldo o movimientos sin error, o el FAQ devolvió secciones), `sin_informacion` (el FAQ no devolvió nada), `error` (usó tools y todas fallaron) y `sin_tools` (respondió sin usar tools).

#### Scenario: Derivación y después un error
- **WHEN** el LLM deriva y el pedido siguiente a la API falla
- **THEN** el turno es `error` y tiene el evento de la derivación

#### Scenario: FAQ sin resultados
- **WHEN** el LLM busca en el FAQ, no encuentra nada y responde que no tiene esa información
- **THEN** el turno es `sin_informacion`

#### Scenario: Todas las tools fallaron
- **WHEN** el LLM pide movimientos con un límite inválido, recibe el error y responde sin volver a intentar
- **THEN** el turno es `error`, no `sin_tools`

#### Scenario: Un error y después la tool bien
- **WHEN** el LLM pide movimientos con un límite inválido y en la ronda siguiente los pide bien
- **THEN** el turno es `con_datos`

#### Scenario: Saludo
- **WHEN** el cliente escribe "hola" y el LLM responde sin usar tools
- **THEN** el turno es `sin_tools`

### Requirement: Id de conversación
Cada conversación SHALL tener un id al azar, que no se deriva del cliente ni del teléfono, y que cambia con cada `/login` exitoso y cada `/logout`. Un `/login` fallido no lo cambia.

#### Scenario: Cambio de cliente
- **WHEN** Lucía escribe un mensaje, hace `/login` como Martín y escribe otro
- **THEN** los dos turnos tienen ids de conversación distintos

### Requirement: Comandos
Un comando SHALL dejar un registro con un valor cerrado (`login_ok`, `login_fallido`, `logout`, `desconocido`) en la conversación en la que se escribió, sin su argumento. Los comandos no cuentan en los porcentajes de resultado ni en el total de conversaciones.

#### Scenario: Login fallido
- **WHEN** el cliente escribe `/login +5491100000000`, que no es de ningún cliente
- **THEN** queda un registro `login_fallido` y el teléfono no está en ninguna tabla de métricas

### Requirement: Una falla de la métrica no rompe la respuesta
Si la base falla al escribir el registro, el cliente SHALL recibir la misma respuesta, con sus advertencias y confirmaciones de ticket; en el log queda solo el tipo del error.

#### Scenario: Base bloqueada
- **WHEN** la escritura de la métrica da un error de la base
- **THEN** el cliente recibe la respuesta del LLM y el log no tiene texto del cliente

### Requirement: Reporte de métricas
`uv run nimbo-stats` SHALL mostrar el total de conversaciones y de turnos, el porcentaje de turnos con cliente identificado, la cantidad y el porcentaje de cada resultado, las conversaciones con al menos una derivación, las tools más usadas, las secciones del FAQ, las categorías de ticket, los datos sensibles y los comandos. Abre la base en solo lectura y nunca la crea.

#### Scenario: Sin base
- **WHEN** `nimbo.db` no existe
- **THEN** dice que todavía no hay datos y no crea el archivo
