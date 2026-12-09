# sensitive-data-filter Specification

## Purpose

Encuentra y oculta los datos sensibles que un cliente escribe en el chat (tarjeta, códigos, clave), para que nunca lleguen al LLM ni queden guardados.

## Requirements

### Requirement: Resultado del filtro
El sistema SHALL recibir el texto que escribió el cliente y devolver el texto enmascarado junto con el conjunto de tipos de dato sensible que encontró: tarjeta, código y clave. El filtro SHALL ser determinista y no SHALL usar el LLM. Cada dato encontrado SHALL reemplazarse por una etiqueta sin dígitos: `[TARJETA OCULTA]`, `[CÓDIGO OCULTO]` o `[CLAVE OCULTA]`. El resto del texto SHALL quedar igual.

#### Scenario: Texto sin datos sensibles
- **WHEN** el cliente escribe "¿cuál es mi saldo?"
- **THEN** el texto vuelve sin cambios y el conjunto de tipos está vacío

#### Scenario: Filtrar dos veces da lo mismo
- **WHEN** se filtra dos veces "mi tarjeta es 4111 1111 1111 1111, mi clave es Nimbo2024 y el cvv es 123 y después pagué 1500 pesos"
- **THEN** la segunda pasada devuelve el mismo texto que la primera: ni `[CLAVE OCULTA]` se toma como clave ni "CÓDIGO" o "CLAVE" de una máscara cuentan como palabras de contexto (el 1500 queda)

### Requirement: Número de tarjeta
El sistema SHALL enmascarar como tarjeta 13 a 19 dígitos que pasen Luhn, pegados o en grupos 4-4-4-4 (más un grupo final opcional de 1 a 3) o 4-6-5 separados por espacio o guion, sin dígitos pegados antes ni después. Precedidos por "+" SHALL tomarse como teléfono. Si un 4-4-4-4 con grupo final no pasa Luhn pero sus 16 primeros dígitos sí, SHALL enmascararse solo la tarjeta.

#### Scenario: Tarjeta con espacios
- **WHEN** el cliente escribe "mi tarjeta es 4111 1111 1111 1111"
- **THEN** el texto queda "mi tarjeta es [TARJETA OCULTA]" y se informa el tipo tarjeta

#### Scenario: Tarjeta con guiones
- **WHEN** el cliente escribe "4111-1111-1111-1111"
- **THEN** queda "[TARJETA OCULTA]"

#### Scenario: Tarjeta pegada
- **WHEN** el cliente escribe "4111111111111111"
- **THEN** queda "[TARJETA OCULTA]"

#### Scenario: Tarjeta en grupos 4-6-5
- **WHEN** el cliente escribe "3782 822463 10005"
- **THEN** queda "[TARJETA OCULTA]"

#### Scenario: Tarjeta seguida de un número corto
- **WHEN** el cliente escribe "4111 1111 1111 1111 123" (los 19 dígitos no pasan Luhn, los 16 de la tarjeta sí)
- **THEN** queda "[TARJETA OCULTA] 123"

#### Scenario: Número que no pasa Luhn
- **WHEN** el cliente escribe "4111 1111 1111 1112"
- **THEN** el texto no cambia (costo aceptado: una tarjeta mal tipeada no se enmascara)

#### Scenario: Teléfono con "+" que pasa Luhn
- **WHEN** el cliente escribe "mi teléfono es +5491155550003" (13 dígitos que pasan Luhn)
- **THEN** el texto no cambia

#### Scenario: Teléfono de un cliente
- **WHEN** el cliente escribe "+5491155550001"
- **THEN** el texto no cambia

#### Scenario: Teléfono pegado sin "+" que pasa Luhn
- **WHEN** el cliente escribe "5491155550003"
- **THEN** se enmascara como tarjeta (riesgo residual documentado: sin "+" no se distingue de una tarjeta)

#### Scenario: CBU de 22 dígitos
- **WHEN** el cliente escribe "mi CBU es 2850590940090418135201"
- **THEN** el texto no cambia, aunque algún tramo de 13 a 19 de sus dígitos pase Luhn

#### Scenario: Números que no son tarjetas
- **WHEN** el cliente escribe un DNI ("mi DNI es 30123456"), el 0800 ("0800-555-6462"), un monto ("$254.300,50" o "1200"), una fecha ("08/12/2026") o "la tarjeta terminada en 4417"
- **THEN** el texto no cambia

### Requirement: Clave de home banking
El sistema SHALL enmascarar como clave la palabra que sigue a un conector ("es", ":" o "=") cuando antes del conector aparece "clave", "contraseña" o "password" (sin importar tildes ni mayúsculas), con como máximo 3 palabras en el medio y sin un `.`, `?` o `!` entre ellos. La puntuación final de esa palabra SHALL quedar fuera de la máscara. Sin conector, la regla de clave no SHALL aplicarse.

#### Scenario: Clave con "es"
- **WHEN** el cliente escribe "mi clave es Nimbo2024"
- **THEN** queda "mi clave es [CLAVE OCULTA]" y se informa el tipo clave

#### Scenario: Puntuación y resto de la pregunta
- **WHEN** el cliente escribe "mi clave es Nimbo2024. ¿Por qué no puedo entrar?"
- **THEN** queda "mi clave es [CLAVE OCULTA]. ¿Por qué no puedo entrar?"

#### Scenario: Contraseña con dos puntos
- **WHEN** el cliente escribe "Contraseña: abc123"
- **THEN** queda "Contraseña: [CLAVE OCULTA]"

#### Scenario: Password en mayúsculas
- **WHEN** el cliente escribe "PASSWORD = abc123"
- **THEN** queda "PASSWORD = [CLAVE OCULTA]"

#### Scenario: Palabras entre "clave" y el conector
- **WHEN** el cliente escribe "mi clave de home banking es Nimbo2024"
- **THEN** queda "mi clave de home banking es [CLAVE OCULTA]"

#### Scenario: Más de 3 palabras entre "clave" y el conector
- **WHEN** el cliente escribe "mi clave de la app nueva es Nimbo2024"
- **THEN** el texto no cambia (límite documentado: hay 4 palabras en el medio)

#### Scenario: Falso positivo aceptado
- **WHEN** el cliente escribe "mi clave es incorrecta"
- **THEN** queda "mi clave es [CLAVE OCULTA]" (falso positivo documentado)

#### Scenario: Falso positivo aceptado con palabras en el medio
- **WHEN** el cliente escribe "la clave de home banking es incorrecta"
- **THEN** queda "la clave de home banking es [CLAVE OCULTA]" (falso positivo documentado)

#### Scenario: Sin conector
- **WHEN** el cliente escribe "olvidé mi clave nueva"
- **THEN** el texto no cambia

### Requirement: Códigos con contexto
El sistema SHALL enmascarar como código cada número de 3 a 8 dígitos entre las 5 palabras siguientes a una palabra de contexto (cvv, cvc, sms; codigo, token, pin, clave y sus plurales; sin importar tildes ni mayúsculas), sin cruzar `.`, `?` o `!`. El número no SHALL estar pegado a letras ni dígitos ni ser parte de un monto ("1.500"). Una palabra de contexto dentro de una máscara no SHALL contar.

#### Scenario: CVV
- **WHEN** el cliente escribe "mi cvv es 123"
- **THEN** queda "mi cvv es [CÓDIGO OCULTO]" y se informa el tipo código

#### Scenario: Código de SMS
- **WHEN** el cliente escribe "el código del sms es 482913"
- **THEN** queda "el código del sms es [CÓDIGO OCULTO]"

#### Scenario: "Código" a secas y sin tildes
- **WHEN** el cliente escribe "me llegó el CODIGO 4829"
- **THEN** queda "me llegó el CODIGO [CÓDIGO OCULTO]"

#### Scenario: CVV en mayúsculas a 5 palabras
- **WHEN** el cliente escribe "el CVV de mi tarjeta es 123"
- **THEN** queda "el CVV de mi tarjeta es [CÓDIGO OCULTO]"

#### Scenario: Falso positivo aceptado en la ventana
- **WHEN** el cliente escribe "el pin lo cambié hace 120 días"
- **THEN** queda "el pin lo cambié hace [CÓDIGO OCULTO] días" (falso positivo documentado: el número está en la 4.ª palabra)

#### Scenario: Número fuera de la ventana
- **WHEN** el cliente escribe "el pin lo cambié hace más de 120 días"
- **THEN** el texto no cambia (el número está en la 6.ª palabra)

#### Scenario: Palabra de contexto en plural
- **WHEN** el cliente escribe "los códigos son 1234 y 5678"
- **THEN** queda "los códigos son [CÓDIGO OCULTO] y [CÓDIGO OCULTO]"

#### Scenario: Varios números en la ventana
- **WHEN** el cliente escribe "el código es 123 o 456"
- **THEN** queda "el código es [CÓDIGO OCULTO] o [CÓDIGO OCULTO]"

#### Scenario: Ventanas que se superponen
- **WHEN** el cliente escribe "el cvv es 123 y el pin es 4567"
- **THEN** queda "el cvv es [CÓDIGO OCULTO] y el pin es [CÓDIGO OCULTO]"

#### Scenario: Palabra de contexto dentro de una máscara
- **WHEN** el cliente escribe "mi clave es Nimbo2024 y después pagué 1500 pesos"
- **THEN** queda "mi clave es [CLAVE OCULTA] y después pagué 1500 pesos": la palabra "CLAVE" de la máscara no cuenta como palabra de contexto

#### Scenario: La puntuación corta la ventana
- **WHEN** el cliente escribe "¿cuál es mi clave? tengo 1500 pesos"
- **THEN** el texto no cambia

#### Scenario: Monto cerca de una palabra de contexto
- **WHEN** el cliente escribe "el token me cobró $1.500"
- **THEN** el texto no cambia

#### Scenario: Números sin contexto
- **WHEN** el cliente escribe "mostrame los últimos 10 movimientos", "mi DNI es 30123456" o "transferí 1200 pesos"
- **THEN** el texto no cambia

#### Scenario: Número de gestión
- **WHEN** el cliente escribe "el número de gestión es 12345"
- **THEN** el texto no cambia ("número" no es palabra de contexto)

### Requirement: Orden y varios datos en un mensaje
El sistema SHALL aplicar las reglas en este orden: tarjeta, clave, código. Un mismo dato SHALL enmascararse una sola vez, con el tipo de la primera regla que lo toma. Un mensaje con varios datos SHALL enmascararlos todos e informar todos sus tipos.

#### Scenario: Clave numérica
- **WHEN** el cliente escribe "mi clave es 1234"
- **THEN** queda "mi clave es [CLAVE OCULTA]" y el único tipo informado es clave

#### Scenario: Clave del token
- **WHEN** el cliente escribe "mi clave del token es 482913"
- **THEN** queda "mi clave del token es [CLAVE OCULTA]" y el único tipo informado es clave (la regla de clave va antes y ahora admite palabras en el medio)

#### Scenario: Código cerca de "clave" sin conector
- **WHEN** el cliente escribe "la clave del token 482913"
- **THEN** queda "la clave del token [CÓDIGO OCULTO]" y el único tipo informado es código

#### Scenario: Tarjeta después de un conector de clave
- **WHEN** el cliente escribe "mi clave es 4111 1111 1111 1111"
- **THEN** queda "mi clave es [TARJETA OCULTA]" y el único tipo informado es tarjeta (si la regla de clave fuera antes, tomaría solo "4111" y quedarían dígitos de la tarjeta a la vista)

#### Scenario: Tarjeta dentro de la ventana de un código
- **WHEN** el cliente escribe "el sms decía que mi tarjeta 4111 1111 1111 1111 está bloqueada"
- **THEN** queda "el sms decía que mi tarjeta [TARJETA OCULTA] está bloqueada" y el único tipo informado es tarjeta (si la regla de código fuera antes, enmascararía "4111" y dejaría 12 dígitos a la vista)

#### Scenario: Dos datos en el mismo mensaje
- **WHEN** el cliente escribe "mi tarjeta es 4111 1111 1111 1111 y el cvv 123"
- **THEN** queda "mi tarjeta es [TARJETA OCULTA] y el cvv [CÓDIGO OCULTO]" y se informan los tipos tarjeta y código
