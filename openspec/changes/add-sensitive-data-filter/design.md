# Design

## Context

- Ver `proposal.md` (Why). Las 5 decisiones de base y las resoluciones del explore están en `DECISIONES.md` 1.23; este diseño no las reabre, las baja a detalle.
- `clients.py` y `faq.py` sentaron el estilo: módulo plano, dataclasses `frozen`, funciones simples, `re` compilado a nivel de módulo, sin dependencias nuevas.
- Mediciones con Luhn hechas en el explore: alrededor del 10% de los teléfonos `+54911…` pasa Luhn (por ejemplo `+5491155550003`); el 0800 pasa pero tiene 11 dígitos; un CBU de 22 dígitos tiene 5 tramos de 13 a 19 dígitos que pasan Luhn si no se exigen bordes; las tarjetas de prueba 4111111111111111, 5500000000000004 y 378282246310005 pasan.

## Goals / Non-Goals

**Goals:**
- Un filtro determinista y explicable línea por línea, con los falsos positivos del material cubiertos por tests.
- Que cada regla tenga un test que falle si se la rompe (comprobación por mutación).

**Non-Goals:**
- Detectar cualquier forma posible de escribir un dato sensible: los límites conocidos quedan documentados abajo.
- Armar la advertencia o decidir cuándo mostrarla (agente o canal).

## Decisions

### 1. Dónde vive y qué devuelve
- Módulo `src/nimbo/sensitive.py` con una función `mask_sensitive(text: str) -> FilterResult`.
- **Elegida: T1.** `@dataclass(frozen=True) FilterResult(text: str, found: frozenset[SensitiveKind])`, con `SensitiveKind(StrEnum)`: `CARD`, `CODE`, `PASSWORD`.
  - Pros: explícito y tipado; el agente arma una advertencia por tipo; inmutable como el resto de los modelos.
  - Contras: un tipo más.
- T2. Una tupla `(str, set[str])`. Pros: mínima. Contras: strings sueltos y el orden de la tupla es implícito.
- T3. Lista de posiciones y tipos de cada hallazgo. Pros: máximo detalle. Contras: nadie la usa; sobreingeniería.
- Alternativa descartada en 1.23: que el filtro devuelva la advertencia ya escrita (mezcla presentación con detección).

### 2. Tarjeta
- **Elegida: G2 con bordes de dígitos y regla del "+".** Candidatos: 13 a 19 dígitos pegados, o grupos 4-4-4-4 (con un grupo final opcional de 1 a 3) o 4-6-5 separados por un espacio o un guion. Sin dígito pegado antes ni después, y sin "+" delante. Cada candidato se valida con Luhn sobre sus dígitos; si no pasa, queda como estaba. Excepción aprobada en la revisión del grupo 2: si un 4-4-4-4 con grupo final no pasa Luhn, se reintenta sin el grupo final, así "4111 1111 1111 1111 123" (tarjeta y un CVV sin palabra de contexto) queda "[TARJETA OCULTA] 123" en vez de dejar pasar la tarjeta.
  - Pros: calza con cómo se escribe una tarjeta; puntos, comas y barras (montos y fechas) nunca arman una; el CBU queda afuera por los bordes; el teléfono con "+" queda afuera aunque pase Luhn.
  - Contras: una tarjeta con agrupaciones raras ("4111 11111111 1111", o una de 14 dígitos en 4-6-4) se escapa; un teléfono pegado sin "+" que pase Luhn se enmascara (ver riesgos).
- G1. Cualquier separador entre dígitos. Pros: atrapa todo. Contras: montos o fechas seguidos pueden sumar 13 dígitos o más.
- Alternativa descartada en 1.23: solo por largo, sin Luhn (enmascararía un CBU o un número de gestión).
- Luhn es una función propia de pocas líneas (`_passes_luhn(digits: str) -> bool`), testeada con las tarjetas de prueba y con un dígito cambiado.

### 3. Clave
- **Elegida: K1, con hasta 3 palabras entre la palabra clave y el conector.** "clave", "contraseña" o "password"; como máximo 3 palabras en el medio, sin cruzar `.`, `?` o `!`; un conector (`es` entre espacios, o `:` o `=` con espacios opcionales) y la palabra siguiente: una secuencia sin espacios a la que se le saca la puntuación final (`. , ; : ! ?`). Una palabra que empieza con `[` no es una clave (así una máscara ya puesta no se vuelve a tomar).
  - Pros: el resto de la pregunta sobrevive; "mi clave de home banking es Nimbo2024" se enmascara.
  - Contras: "mi clave es incorrecta" y "la clave de home banking es incorrecta" se enmascaran (falsos positivos aceptados, con test); una clave con espacios se enmascara a medias.
- **Criterio (igual que C1):** enmascarar de más es barato y dejar pasar un dato no. Por eso se admiten palabras en el medio aunque sumen falsos positivos.
- K1 sin palabras en el medio. Pros: menos falsos positivos. Contras: deja pasar "mi clave de home banking es Nimbo2024", una forma común de escribirlo.
- K2. Hasta el fin de la oración. Pros: atrapa claves con espacios. Contras: se come la pregunta ("mi clave es X y no puedo entrar").
- K3. La palabra siguiente, sin conector. Pros: atrapa "clave Nimbo2024". Contras: "clave nueva", "clave bloqueada" se enmascaran.
- Lista de palabras que no son claves (incorrecta, nueva, bloqueada…). Descartada: más reglas para mantener y defender.
- Alternativa descartada en 1.23: no detectar la clave (solo quedaría la advertencia del prompt).

### 4. Códigos
- **Elegida: D1 con ventana de 5 palabras, y C1.** Una palabra de contexto (cvv, cvc, codigo, token, sms, pin, clave) y, entre las 5 palabras siguientes y sin cruzar `.`, `?` o `!`, un número de 3 a 8 dígitos. "Palabra" es una secuencia sin espacios. El número tiene bordes: no está pegado a letras ni a dígitos, ni forma parte de un monto con separadores (no hay `.` o `,` seguidos de dígitos a sus costados). Se enmascara solo el número.
  - Pros: cubre "mi cvv es 123", "el código del sms es 482913" y "el cvv de mi tarjeta es 123" (5.ª palabra); la puntuación evita tomar un número de otra oración.
  - **Todos los números de la ventana** se enmascaran ("el código es 123 o 456"), y **las ventanas se pueden superponer**: la búsqueda consume solo la palabra de contexto y mira la ventana hacia adelante sin consumirla; así, en "el cvv es 123 y el pin es 4567", "pin" (que está dentro de la ventana de "cvv") abre su propia ventana. Se juntan las posiciones de todos los números y se reemplazan al final, de derecha a izquierda, para que los reemplazos no corran las posiciones pendientes.
  - Una palabra de contexto precedida por `[` no cuenta: las máscaras `[CÓDIGO OCULTO]` y `[CLAVE OCULTA]` contienen "CÓDIGO" y "CLAVE".
  - **Plural opcional** para codigo, token, pin y clave (agregado en la revisión del grupo 4): "los códigos son 1234 y 5678" enmascara los dos. cvv, cvc y sms quedan sin plural.
  - Contras: "el pin lo cambié hace 120 días" se enmascara (falso positivo aceptado, con test); "mi código de gestión es 12345" se enmascara (se evita con el formato del número de gestión, pendiente de `add-human-escalation`).
- **Criterio:** enmascarar de más es barato y dejar pasar un dato no. Por eso la ventana pasó de 3 a 5 palabras al revisar la propuesta.
- Ventana de 3 palabras. Pros: menos falsos positivos. Contras: deja pasar "el cvv de mi tarjeta es 123".
- D2. Cualquier número en la misma oración. Pros: más cobertura. Contras: "clave? tengo 1500 pesos" sin la regla de puntuación, o "el token me cobró 1500 de comisión", enmascaran montos.
- D3. El número pegado a la palabra (con `es` o `:` opcional). Pros: casi sin falsos positivos. Contras: deja escapar frases comunes.
- C2. Exigir un calificador para "código" ("de seguridad", "del sms"). Descartada: deja escapar el caso más común ("me llegó el código 482913").
- Alternativa descartada en 1.23: cualquier grupo de 3 a 6 dígitos (rompe montos, horarios y "mostrame 10 movimientos").
- **Bordes del número (detalle elegido por Claude Code, a revisar):** la consigna del usuario dice "con bordes". Se interpreta como bordes de palabra más el caso de montos: así "Nimbo2024" no pierde el "2024" y "$1.500" no pierde el "500".

### 5. Tildes y mayúsculas
- **Elegida: clases de caracteres en las expresiones (`c[oó]digo`, `contrase[nñ]a`) y todas las expresiones compiladas con `re.IGNORECASE`,** así "CVV", "Código", "PASSWORD" y el conector "ES" también entran.
  - Pros: se busca sobre el texto original, así que las posiciones del reemplazo son exactas.
  - Contras: hay que escribir las variantes con tilde de cada palabra (son pocas).
- Normalizar el texto como en `faq.py` (NFD) antes de buscar. Descartada: cambia el largo del texto y obliga a mapear posiciones para reemplazar sobre el original.

### 6. Orden de aplicación
- **Elegida: tarjeta, clave, código,** cada regla con `re.sub` y una función que anota el tipo encontrado.
  - Pros: la regla de clave es más específica (exige conector), así que "mi clave es 1234" queda como clave; como las máscaras no tienen dígitos, una regla posterior nunca toma un dato ya enmascarado.
  - Contras: el orden importa y hay que testearlo. Con palabras en el medio, "mi clave del token es 482913" también queda como clave (tiene conector); "la clave del token 482913", sin conector, queda como código.
- Código antes que clave. Descartada: "mi clave es 1234" sería un código y "mi clave es Nimbo2024" una clave, con advertencias distintas para el mismo dato.

### 7. Máscara
- **Elegida: R1.** `[TARJETA OCULTA]`, `[CÓDIGO OCULTO]`, `[CLAVE OCULTA]`.
  - Pros: el LLM entiende qué pasó y puede explicárselo al cliente; sin dígitos, filtrar dos veces da lo mismo (test de idempotencia).
  - Contras: ninguno relevante.
- R2. Dejar los últimos 4 dígitos. Pros: el cliente ve qué tarjeta era. Contras: el asistente no los necesita y quedan dígitos para volver a filtrar.
- R3. Asteriscos sin etiqueta. Pros: simple. Contras: el LLM no sabe qué dato era.

### 8. Integración (para `add-assistant-agent` y `add-conversation-history`)
- **El canal procesa `/login` antes del filtro:** el comando nunca llega al LLM y el teléfono del login nunca pasa por acá.
- Todo otro mensaje del cliente pasa por `mask_sensitive` antes de llegar al historial y al LLM. Si `found` no está vacío, el agente o el canal advierte al cliente según los tipos. En el historial se guarda solo `FilterResult.text`.
- Al detectar no se bloquea el mensaje: el LLM recibe la pregunta con el dato oculto (alternativa descartada en 1.23: bloquear el mensaje entero).

## Risks / Trade-offs

- [Teléfono pegado sin "+" que pasa Luhn, como "5491155550003", se enmascara como tarjeta] → Riesgo aceptado y documentado con un test: es poco frecuente, se pierde un dato que el asistente no necesita, y el teléfono del login no pasa por el filtro.
- [Tarjeta mal tipeada (no pasa Luhn) o con agrupaciones raras no se enmascara] → Costo aceptado de la decisión 1 de 1.23; la advertencia del prompt sigue como segunda barrera.
- [Códigos que se escapan: un número a 6 palabras o más de la palabra de contexto ("el pin lo cambié hace más de 120 días")] → Límite de la ventana de 5 palabras, documentado con test; agrandarla suma falsos positivos con montos y cantidades.
- [Números que no son códigos se enmascaran dentro de la ventana: "el pin lo cambié hace 120 días"] → Falso positivo aceptado con test: el LLM pierde un número que casi nunca necesita para responder.
- [Un año cerca de una palabra de contexto se enmascara: "el token vence en 2027"] → Falso positivo aceptado, mismo criterio: el año tiene 4 dígitos y no se distingue de un código.
- [Un código escrito con punto o coma se toma como monto y pasa: "mi pin es 1.234"] → Límite aceptado: los bordes de monto son los que evitan enmascarar "$1.500" y "250,50"; un PIN casi nunca se escribe con separador de miles.
- [Claves que se escapan: más de 3 palabras antes del conector ("mi clave de la app nueva es Nimbo2024"), sin conector ("clave Nimbo2024") y claves con espacios] → Límite de K1, documentado con test. La advertencia del prompt sigue como segunda barrera.
- ["mi clave es incorrecta", "la clave de home banking es incorrecta" y frases parecidas ("la clave del cajero no es la misma") se enmascaran] → Falsos positivos aceptados; los dos primeros con test. El LLM pierde una palabra, pero la pregunta se entiende por contexto.
- ["mi código de gestión es 12345" se enmascara] → Se evita con el formato del número de gestión (`add-human-escalation`).
