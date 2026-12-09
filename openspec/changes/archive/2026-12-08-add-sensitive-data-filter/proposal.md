# Proposal

## Why

Un cliente puede escribir en el chat el número de su tarjeta, el CVV, un código de SMS o token, o su clave de home banking. `seguridad.md` dice que el banco nunca los pide, y ese dato no tiene que llegar a la API del LLM ni quedar guardado en el historial. Esto no puede depender de que el modelo se porte bien. Antes de armar el agente (`add-assistant-agent`) hace falta un filtro en código, testeado, que los encuentre y los oculte.

## What Changes

- Una función pura, sin LLM ni canal, que recibe el texto del cliente y devuelve el texto enmascarado y el conjunto de tipos de dato que encontró (tarjeta, código, clave).
- **Tarjeta:** 13 a 19 dígitos, pegados o en grupos de tarjeta (4-4-4-4 con un grupo final opcional de 1 a 3, o 4-6-5) separados por espacio o guion, con bordes de dígitos, que pasen Luhn. Una secuencia que empieza con "+" es un teléfono y no se evalúa.
- **Código (CVV, token, SMS):** una palabra de contexto (cvv, cvc, codigo, token, sms, pin, clave, sin importar tildes ni mayúsculas) y, entre las 5 palabras siguientes y sin cruzar `. ? !`, un número de 3 a 8 dígitos.
- **Clave:** "clave", "contraseña" o "password", hasta 3 palabras en el medio, un conector (`es`, `:` o `=`) y la palabra siguiente, sin la puntuación final.
- Orden de aplicación: tarjeta, clave, código.
- Máscaras con etiqueta y sin dígitos: `[TARJETA OCULTA]`, `[CÓDIGO OCULTO]`, `[CLAVE OCULTA]`. Filtrar dos veces da lo mismo que filtrar una.
- Tests con los falsos positivos que no se tienen que enmascarar y los casos que sí, más comprobación por mutación.

## Capabilities

### New Capabilities
- `sensitive-data-filter`: detección y enmascarado de datos sensibles (tarjeta, códigos, clave) en el texto que escribe el cliente, antes de que llegue al LLM o se guarde.

### Modified Capabilities
<!-- Ninguna: client-accounts y faq-search no cambian. -->

## Fuera de alcance

- El texto de la advertencia al cliente y en qué momento se muestra: lo arma el agente o el canal a partir de los tipos encontrados (`add-assistant-agent`).
- Llamar al filtro desde el canal y el agente. El comando `/login` lo procesa el canal **antes** del filtro, así que el teléfono del login nunca pasa por acá (`add-assistant-agent`).
- Guardar en el historial solo el texto enmascarado (`add-conversation-history`).
- El formato del número de gestión, que no puede tener 3 a 8 dígitos seguidos (`add-human-escalation`).
- Filtrar las respuestas del asistente: el LLM nunca recibe el dato, así que no puede repetirlo.
- Otros datos personales (DNI, CBU, email, dirección): no son secretos de acceso y el asistente puede necesitarlos.
- Claves con espacios, claves sin conector ("clave Nimbo2024") o con más de 3 palabras antes del conector, y tarjetas con agrupaciones poco comunes: límites documentados en el diseño.

## Impact

- Nuevo módulo `src/nimbo/sensitive.py`.
- Tests nuevos en `tests/test_sensitive.py`.
- Sin dependencias nuevas: solo la biblioteca estándar (`re`, `dataclasses`, `enum`).
