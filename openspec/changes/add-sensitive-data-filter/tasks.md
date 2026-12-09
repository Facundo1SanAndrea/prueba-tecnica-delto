# Tasks

## 1. Tipos del resultado y Luhn

- [x] 1.1 En `src/nimbo/sensitive.py`, crear `SensitiveKind(StrEnum)` (`CARD`, `CODE`, `PASSWORD`), la dataclass `frozen` `FilterResult(text, found: frozenset[SensitiveKind])`, la función privada `_passes_luhn(digits: str) -> bool` y `mask_sensitive(text)` que por ahora devuelve el texto sin cambios y `found` vacío; verificar con `uv run ruff check .`
- [x] 1.2 Tests en `tests/test_sensitive.py`: Luhn acepta 4111111111111111, 5500000000000004 y 378282246310005, y rechaza 4111111111111112 y un dígito cambiado en el medio; "¿cuál es mi saldo?" vuelve igual con `found` vacío; `FilterResult` es inmutable. Verificar con `uv run pytest` y comprobación por mutación (no duplicar los dígitos alternos, duplicar los de la posición equivocada, no restar 9 cuando el doble pasa de 9), borrando `__pycache__` antes de cada corrida
- [x] 1.3 Revisión del usuario y commit

## 2. Tarjeta

- [x] 2.1 Implementar la regla de tarjeta: 13 a 19 dígitos pegados, o grupos 4-4-4-4 (con un grupo final opcional de 1 a 3) o 4-6-5 separados por espacio o guion; sin dígito pegado antes ni después y sin "+" delante; validada con Luhn; reemplazada por `[TARJETA OCULTA]` con el tipo `CARD`; verificar con `uv run ruff check .`
- [x] 2.2 Tests con los escenarios del requisito "Número de tarjeta": con espacios, con guiones, pegada, 4-6-5; no pasa Luhn; `+5491155550003` (pasa Luhn) y `+5491155550001` no se enmascaran; `5491155550003` pegado sí (riesgo documentado); CBU `2850590940090418135201` no; DNI, 0800, montos ("$254.300,50", "1200"), fecha y "la tarjeta terminada en 4417" no; más los teléfonos de `clientes.json`, que no se enmascaran. Verificar con `uv run pytest` y comprobación por mutación (sin Luhn, sin la regla del "+", sin bordes de dígitos, cualquier separador entre dígitos, largo mínimo 11 en vez de 13)
- [x] 2.3 Revisión del usuario y commit

## 3. Clave

- [x] 3.1 Implementar la regla de clave después de la de tarjeta: "clave", "contraseña" o "password" (con o sin tilde), hasta 3 palabras en el medio sin cruzar `. ? !`, conector `es`, `:` o `=`, y la palabra siguiente sin la puntuación final, salvo que empiece con `[`; expresión compilada con `re.IGNORECASE`; reemplazada por `[CLAVE OCULTA]` con el tipo `PASSWORD`; verificar con `uv run ruff check .`
- [x] 3.2 Tests con los escenarios del requisito "Clave de home banking": "mi clave es Nimbo2024"; con punto final y una pregunta después; "Contraseña: abc123", "contrasena = abc123" y "PASSWORD = abc123"; "mi clave de home banking es Nimbo2024" se enmascara; "mi clave de la app nueva es Nimbo2024" no (4 palabras en el medio); "mi clave es incorrecta" y "la clave de home banking es incorrecta" se enmascaran (falsos positivos documentados); "olvidé mi clave nueva" no cambia; "mi clave es [CLAVE OCULTA]" no cambia. Verificar con `uv run pytest` y comprobación por mutación (sin conector obligatorio, hasta 4 palabras en el medio, sin palabras en el medio, puntuación final dentro de la máscara, sin la excepción de `[`, sin "contraseña", sin "password", sensible a tildes, sin `re.IGNORECASE`)
- [x] 3.3 Revisión del usuario y commit

## 4. Códigos

- [x] 4.1 Implementar la regla de código después de la de clave: palabra de contexto (cvv, cvc, codigo, token, sms, pin, clave; con o sin tilde) (plural opcional para codigo, token, pin y clave, agregado en la revisión) y, entre las 5 palabras siguientes y sin cruzar `. ? !`, un número de 3 a 8 dígitos no pegado a letras ni dígitos ni parte de un monto con separadores; expresión compilada con `re.IGNORECASE` y con la guarda `(?<!\[)` para que "CÓDIGO" y "CLAVE" de una máscara no cuenten; se enmascaran todos los números de la ventana, con ventanas que se pueden superponer; se reemplaza solo el número por `[CÓDIGO OCULTO]` con el tipo `CODE`; verificar con `uv run ruff check .`
- [x] 4.2 Tests con los escenarios del requisito "Códigos con contexto": "mi cvv es 123"; "el código del sms es 482913"; "me llegó el CODIGO 4829"; "el CVV de mi tarjeta es 123" (5.ª palabra) sí; "el pin lo cambié hace 120 días" sí (falso positivo documentado); "el pin lo cambié hace más de 120 días" no (6.ª palabra); "¿cuál es mi clave? tengo 1500 pesos" no; "el token me cobró $1.500" no; "mostrame los últimos 10 movimientos", "mi DNI es 30123456" y "transferí 1200 pesos" no; "el número de gestión es 12345" no; un número de 2 dígitos y uno de 9 después de "cvv" no; "el código es 123 o 456" (dos números) y "el cvv es 123 y el pin es 4567" (ventanas superpuestas) sí; "mi clave es Nimbo2024 y después pagué 1500 pesos" conserva el 1500; idempotencia con tarjeta, clave y código en el mismo mensaje; "los códigos son 1234 y 5678" sí (plural). Verificar con `uv run pytest` y comprobación por mutación (ventana de 4 y de 6 palabras, sin corte por puntuación, rango 2 a 8 o 3 a 9, sin bordes de monto, sin "codigo" en la lista, sin `re.IGNORECASE`, sin la guarda `(?<!\[)`, ventana que se consume, solo el primer número de la ventana, sin plural)
- [x] 4.3 Revisión del usuario y commit

## 5. Orden, varios datos e idempotencia

- [x] 5.1 Tests con los escenarios del requisito "Orden y varios datos en un mensaje" y de "Resultado del filtro": "mi clave es 1234" da solo `PASSWORD`; "mi clave del token es 482913" da solo `PASSWORD`; "la clave del token 482913" da solo `CODE`; "mi tarjeta es 4111 1111 1111 1111 y el cvv 123" da las dos máscaras y `{CARD, CODE}`; filtrar dos veces da lo mismo que una con un mensaje que tiene tarjeta, código y clave. Verificar con `uv run pytest` y comprobación por mutación (código antes que clave, `found` que se pisa en vez de acumular, máscara con un dígito)
- [ ] 5.2 Revisión del usuario y commit

## 6. Cierre

- [ ] 6.1 Correr `uv run ruff format --check .`, `uv run ruff check .` y `uv run pytest` en verde
- [ ] 6.2 Actualizar `PLAN.md` (Paso 4) y `DECISIONES.md` (solo agregando) con las decisiones de implementación de este change; verificar que coincidan con `design.md`. Incluir el hallazgo del grupo 2: `re.sub` no evalúa todas las ventanas de 13 a 19 dígitos de un número largo, sino que toma la más larga, y si Luhn falla sigue después de ella; sin bordes, solo se evalúan los primeros 19 y los últimos 19 dígitos. El CBU de la spec no detectaba la falta de bordes y hizo falta uno armado (`2850590940090418137000`) cuyos primeros y últimos 19 pasan Luhn

## Workflow follow-up

- Archivar el change con `/opsx:archive` después de la revisión del usuario.
